# Résultats d'évaluation (§5)

Ce dossier reçoit les sorties de `evaluation/run_usecase_eval.py` :
`usecase_metrics.csv` et les figures (`eer_by_experiment.png`, …).

## État actuel : **à mesurer**

`usecase_metrics.csv` présent est pour l'instant un **scaffold honnête** : toutes
les métriques valent **« à mesurer »**. Raison : dans l'environnement de
développement, **ni `torch`/`facenet-pytorch` (extraction visage) ni FVC2002**
ne sont disponibles. Aucune valeur n'est inventée (cahier des charges §5, §7).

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
| on | `wrong_key` | requête avec une **autre** clé → codes incomparables, reconnaissance effondrée |
| on | `compromised_key` | attaquant disposant de la clé → démontre que la clé **est** la protection |

Métriques par ligne : **FAR**, **FRR**, **EER**, **rang-1**, **taux de rejet
qualité**, avec **graine** et **taille de galerie**.

## Lecture honnête (§7.4)

Sur petite galerie et jeux **chimériques**, l'EER et surtout la **fusion** sont
**optimistes** et ne préjugent pas d'une performance opérationnelle. Le point
légal le plus faible (capture d'une personne **non enrôlée**) n'est pas une
métrique : il est traité dans le rapport.
