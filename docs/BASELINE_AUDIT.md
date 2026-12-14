# BioMed-ID · audit de départ du 14 décembre 2026

**Décision.** La branche locale `feat/final-integration` peut recevoir l’intégration sélective des moteurs. Le JAR compilé et le pont Python fonctionnent sur des images générées. La recherche hospitalière simulée de bout en bout et les performances sur captures restent à démontrer.

## Provenance et conservation

| Source | État constaté |
| --- | --- |
| [Dépôt officiel](https://github.com/betymahdi/BioMedID) | `git ls-remote` donne `HEAD → main → 4290fbcbfd43dacad4645d70569a62d737894415`. Le dernier commit de `main`, daté du 11 décembre, fusionne `feat/security` à `f0ef61d`. |
| Copie du Bureau | `~/Desktop/BioMedID/BioMedID-main` est une extraction sans métadonnées Git. Ses 80 fichiers suivis de référence sont identiques octet pour octet à ceux de `main`. Les 58 fichiers supplémentaires proviennent de caches Python et Pytest. La copie a été conservée en place. |
| Clone de travail | `~/Desktop/EN/stage/BioMedID`. Clone initialement propre, `origin` sur le dépôt officiel, branches locales `main` et `feat/final-integration` au même commit. Les consultations distantes ont été effectuées en lecture seule. |
| Livraison E3 de décembre | ZIP imbriqué dans un export de téléchargement. SHA-256 `82b0e7a2559d382758ce8668dc21a023e1aef1eea59537780318641c2decec75`. 654 fichiers extraits sous `../BioMedID-references/decembre/source/BioMedID_E3_Livraison/`. |
| Prototype de novembre | Autre ZIP du même export. SHA-256 `aa99b011f2b424f576d3351a7d7a0a1885bfdc2b24109baa5860cb73ba256945`. 66 fichiers extraits sous `../BioMedID-references/novembre/source/projet_final_GroupeNUM_v1.0.0/`. |

Les deux ZIP internes et leurs extractions sont conservés hors Git dans des répertoires privés. Les fichiers extraits ont été vérifiés contre leurs entrées ZIP. La compilation et Pytest sur la livraison utilisent une copie de travail distincte contenant le code et le mapping. Les captures et les binaires fournis en sont exclus.

## Écarts entre main et décembre

Comptage des chemins Python, fins de ligne normalisées pour les comparaisons. Les fichiers de l’archive sont comptés même si son propre `.gitignore` les masquerait.

| Répertoire | main | Décembre | Écarts significatifs |
| --- | ---: | ---: | --- |
| `backend/app/biometrics/` | 3 | 8 | `face.py` traite aussi le statut `deleted`. Ajouts du pont empreinte, de son adaptateur de scores, de la sélection des références actives et des diagnostics de qualité. |
| `backend/app/fusion/` | 6 | 8 | `decision.py`, `orchestrator.py` et `service.py` ajoutent notamment des planchers par modalité. Nouveaux modules de remappage chimérique et de recapture. Contrats, calibration et format de réponse communs identiques. |
| `backend/app/security/` | 13 | 0 | Préserver les modules Python, le schéma SQL et les tests E2 du dépôt. Une copie intégrale de la livraison les ferait disparaître. |
| `backend/tests/` | 26 | 36 | 13 chemins communs identiques, 13 propres à la sécurité sur main et 23 propres à décembre, dont la copie auxiliaire `test_api_response_c.py` ignorée par Git mais collectée par Pytest dans le ZIP. |
| `evaluation/` | 11 | 32 | 21 scripts supplémentaires, notamment empreinte ouverte 1:N, vérification du mapping, démo et études de qualité/recapture. `chimeric_mapping.json` est une entrée additionnelle. Le ZIP omet les fichiers de `evaluation/results/`. |
| `fingerprint-engine/` | Absent | POM, 2 sources Java, JAR fourni | Le POM fixe Java 17 et SourceAFIS 3.18.1. Le build de contrôle a démarré avec le POM et les sources uniquement. |

`requirements-e3.txt` contient les mêmes 25 versions dans les deux sources. Le dépôt utilise UTF-16 LE avec BOM, la livraison un texte lisible en UTF-8. `requirements-e2.txt` fixe les dépendances directes E2. `requirements.txt`, `evaluation/evaluate_fusion.py` et les deux fichiers de tests sous `tests/` sont vides sur main. Le prototype de novembre a un frontend et une API, mais suit un autre scénario incluant la voix, le 1:1 et une autre pile de sécurité. Les preuves de cet audit concernent main et la livraison de décembre.

## Exécutions locales

Les lignes ci-dessous se recouvrent. Chaque total concerne sa propre commande. Les commandes de reproduction figurent dans le [guide d’environnement](ENVIRONMENT_SETUP.md).

| Périmètre et commande | Résultat |
| --- | --- |
| main · `python -m pytest backend/tests/security/ -q` | **139 réussis**, 2 avertissements de dépréciation. Une deuxième exécution avec couverture donne **96 %** sur E2 (821 instructions couvertes sur 853). |
| main · Pytest E3 seul, hors fichier des deux essais sur visages d’origine | **115 réussis**. Validation d’entrées, gabarits numériques, fusion et décisions. Le test d’image vide de visage charge réellement FaceNet. |
| main · `python -m pytest backend/tests/ -q --tb=line`, E2 et E3 installés ensemble | **254 réussis, 2 erreurs de préparation**. Les tests de visage connu et inconnu exigent cinq dossiers de sujets sous `data_local/`. Le clone en contient zéro. |
| main · réinstallation depuis le cache privé, dans un environnement neuf, puis suite hors fichier des deux essais sur visages | **254 réussis**, 2 avertissements. Les 52 distributions ont été installées hors ligne et `pip check` a réussi. Les poids FaceNet étaient dans le cache de la mission. |
| Décembre · même commande complète, copie de code sans captures | **298 réussis, 4 échecs, 2 erreurs de préparation** sur 304 collectés. Les deux erreurs concernent les mêmes essais de visage. Les quatre échecs concernent le rapport de métriques. |
| Décembre · suite sans le fichier des deux essais de visage | **298 réussis, 4 échecs**. Les quatre cas rencontrent le même premier fichier manquant, `evaluation/results/face_metrics.csv`. Le générateur attend également les exports empreinte, calibration, comparaison, scores complets et recapture. |
| Décembre · sous-ensemble autonome | **298 réussis** après exclusion du fichier des deux essais de visage et désélection des quatre cas du rapport. Les tests synthétiques du lecteur de rapport restent actifs. |
| Décembre · `python -m evaluation.verify_chimeric_dataset` sur l’extraction intacte | **`MAPPING_ET_DONNEES_OK=5/5`**. Ce script vérifie les identifiants, l’existence de chemins et la présence du JAR fourni. Il ne lance aucun moteur. |
| Décembre · `mvn clean package` | **BUILD SUCCESS**. Deux sources compilées pour Java 17. Aucun test Java fourni. Maven Shade signale des ressources META-INF en double. Le JAR reconstruit a ensuite servi aux essais Python/Java. |
| Pont Python/Java · deux images PNG de bruit déterministe | **Réussi**. Extraction binaire, relecture des gabarits temporaires et recherche avec deux, une puis zéro référence active. Aucun score cible ni taux de reconnaissance requis. |
| Décembre · `python -m evaluation.evaluate_fingerprint --dataset … --output …` | **Code de sortie 0** sur 80 images TIFF de bruit déterministe, avec le JAR reconstruit. Le script a produit `fingerprint_rankings.csv`, `fingerprint_decisions.csv`, `fingerprint_metrics.csv` et `fingerprint_metrics.json`. Entrées et sorties temporaires supprimées en fin d’essai. Ce contrôle vérifie le fonctionnement du script. |
| E2 · Ruff et Bandit sur les cibles du README | Ruff passe. Bandit termine sans signalement sur les 1 549 lignes analysées. Les deux avertissements Pytest concernent OpenTelemetry et le TestClient Starlette/httpx. |

**Périmètre des données.** Le responsable indique que les droits d’évaluation locale des deux jeux restent à vérifier. Aucun essai de reconnaissance n’a utilisé leurs captures. Les nombres **24/24** connus acceptés et **8/8** inconnus rejetés figurent dans le rapport E3 pour six doigts enrôlés. **CHIMERIC_DEMO_OK=3/3** est le résultat attendu d’un autre protocole, sur cinq associations fictives. Ces valeurs restent historiques ou attendues. Le ZIP ne contient aucune preuve d’appariement réel des deux modalités chez les mêmes personnes.

## Points à reprendre

- Le schéma SQLite E2 contient les comptes, autorisations, nonces et traces. Il manque le stockage métier et les routes pour les patients fictifs, références chiffrées, cas et résumés. La route de recherche dans les tests E2 utilise un moteur injecté de test.
- Le CLI empreinte exige des identifiants numériques et lit une galerie de fichiers CBOR en clair. Le pont sait extraire depuis la mémoire et filtrer des IDs actifs. L’intégration doit encore fournir des références déchiffrées de façon transitoire et relier les IDs internes aux pseudonymes du dossier.
- Le cahier des charges v2.5 (§§ 5.3, 10.7 et 11) et les [contrats E2](CONTRATS_SECURITE.md) imposent l’autorisation préalable, la candidature `unconfirmed` et une seconde décision pour le résumé fictif. Le chemin applicatif qui garantit ces règles reste à assembler.
- `.env.example` documente trois secrets et les durées de validité. Les tests utilisent leurs propres fixtures. `.gitignore` couvre notamment `.env`, `.venv/`, `data_local/`, les bases SQLite et les résultats d’évaluation. Il manque une couverture des chemins `data_fingerprint/`, `gallery_fingerprint*/`, des CBOR et du `target/` Java avant l’import de décembre.
