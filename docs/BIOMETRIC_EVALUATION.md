# Évaluation biométrique — Mission 07

## Statut de mesure

Les métriques biométriques réelles **n'ont pas été mesurées pendant cette
mission**. Les captures originales de visages et d'empreintes du ZIP de
décembre ne sont pas présentes dans l'environnement d'exécution autorisé, et
le droit d'évaluation locale des deux jeux reste à vérifier. Aucun chiffre n'a
donc été déduit, extrapolé ou présenté comme une performance réelle.

| Mesure | Statut Mission 07 | Raison |
| --- | --- | --- |
| Rank-1 / taux d'identification | Non mesuré | Jeu apparié et autorisation absents |
| FPIR | Non mesuré | Évaluation open-set non lancée sur captures réelles |
| FNIR | Non mesuré | Évaluation open-set non lancée sur captures réelles |
| FAR / FRR | Non mesuré | Pas de protocole réel validé |
| EER | Non mesuré | Pas de courbe seuil réelle |
| Calibration de seuil | Non mesurée | Aucun jeu de calibration séparé autorisé |

## Ce qui a été vérifié

- `python evaluation/evaluate_fingerprint.py --help` fonctionne et expose le
  contrat de l'évaluateur.
- Le test d'intégration faciale réel s'ignore proprement lorsque le dataset est
  absent, au lieu de produire une métrique trompeuse.
- Les moteurs et adaptateurs ont été exercés sur des fixtures synthétiques et
  des doubles injectables dans la suite backend.
- Le parcours d'enrôlement HTTP vérifie la production et la conservation d'un
  gabarit chiffré, sans exposer ce gabarit au client.

Les commandes d'évaluation qui attendent des entrées réelles ou un fichier de
résultats (`evaluate_face.py`, `compute_face_metrics.py`) ne peuvent pas être
considérées comme des tests réussis sans ces artefacts. Leurs erreurs d'absence
de données ont été conservées comme limite connue, pas transformées en score.

## Protocole à exécuter après autorisation

1. déposer les captures dans un emplacement local non suivi par Git ;
2. vérifier le mapping sujet/capture et séparer enrôlement, calibration et test ;
3. exécuter les évaluateurs visage et empreinte avec les versions de moteur
   consignées ;
4. produire les tableaux Rank-1, FPIR, FNIR, FAR, FRR et EER avec intervalles
   ou taille d'échantillon ;
5. comparer les seuils sur un jeu de validation indépendant ;
6. archiver les commandes, hashes d'artefacts et autorisations sans publier de
   données biométriques.

Même après cette étape, les résultats resteraient des résultats expérimentaux
universitaires et ne constitueraient pas une preuve d'identification clinique.
