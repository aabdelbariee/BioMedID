# Résultats d'évaluation (§5)

Ce dossier reçoit les sorties de `evaluation/run_usecase_eval.py` :
`usecase_metrics.csv` et les figures (`eer_by_experiment.png`, …).

## État actuel : **à mesurer**

Le CSV fourni reste à mesurer. Le moteur visage a été vérifié sur une image
fictive. Le manifeste associé aux deux jeux de données n’est pas disponible.
Vérifier les conditions d’utilisation des deux jeux avant toute collecte.

Pour produire les **vrais** chiffres :

1. déposer FVC2002 (voir `../../data/README.md`), installer `torch` +
   `facenet-pytorch` ;
2. `python scripts/prepare_data.py --faces 100 --seed 42` ;
3. `python evaluation/run_usecase_eval.py --seed 42 --n-bits 256`.

## Plan d'expériences (12+ lignes)

Pour chaque **modalité** (visage seul, empreinte seule, fusion) :

| BioHash | Scénario de clé | Ce qu'on mesure |
|---|---|---|
| off | — | référence (cosinus sur features brutes) |
| on | `legit` | clé hôpital légitime (galerie et requête même clé) |
| on | `wrong_key` | requêtes projetées avec une autre clé, galerie inchangée |
| on | `compromised_key` | mêmes entrées et clé que le scénario légitime, mêmes scores attendus. Ce témoin ne simule aucune attaque. |

Métriques par ligne : **FAR**, **FRR**, **EER**, **rang-1**, **taux de rejet
qualité**, avec **graine** et **taille de galerie**.

Les deux premières captures valides par identité servent à l’enrôlement. Les
suivantes servent aux requêtes. Pour la fusion, on apparie dans l’ordre les
captures disponibles du même sujet chimérique et on utilise l’intersection des
galeries. Les tailles sont propres à chaque expérience. Le rejet qualité fusionné
est le ratio des captures rejetées au total des captures des deux modalités.
Les ex æquo ne comptent pas comme une première place correcte.

Pour chaque modalité BioHash isolée, `degraded_correct` donne la proportion de
requêtes avec le bon candidat et `degraded_inconclusive` la proportion sans
candidat, en appliquant le seuil et la marge du parcours dégradé. Le rang 1
reste une mesure de classement avant seuil. Les FAR et FRR sont calculés sur les
paires au point du balayage le plus proche de l’égalité. La fusion de référence
est une moyenne de scores. Les décisions de désaccord et d’ambiguïté de l’API
font l’objet de tests distincts.

## Lecture honnête (§7.4)

Sur petite galerie et jeux **chimériques**, l'EER et surtout la **fusion** sont
**optimistes** et ne préjugent pas d'une performance opérationnelle. Le point
légal le plus faible (capture d'une personne **non enrôlée**) n'est pas une
métrique : il est traité dans le rapport.
