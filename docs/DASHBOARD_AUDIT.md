# BioMed-ID · Audit fonctionnel et visuel du tableau de bord

**14 décembre 2026 · Branche `feat/final-integration`**

L’application FastAPI a été exécutée sous Uvicorn sur une adresse locale.
Chaque scénario utilise une nouvelle base SQLite en mémoire avec des comptes
et des événements fictifs. Le navigateur passe par les formulaires, le TOTP et
les routes HTTP de l’application. Les moteurs d’extraction et de comparaison
biométriques utilisent des doubles déterministes de test.

[Vue claire](screenshots/dashboard.png) · [Vue sombre](screenshots/dashboard-sombre.png) · [Vue mobile](screenshots/dashboard-mobile.png) · [Galerie des cinq rôles](FRONTEND_REPORT.md#parcours-des-cinq-rôles)

## Anomalies reproduites et corrections

| Observation | Correction et vérification |
| --- | --- |
| Le changement entre création et consultation laissait le mauvais onglet actif dans le menu. | Le menu, le titre et l’historique suivent désormais le formulaire actif. Retour et avance testés à partir d’un cas ouvert via l’activité récente. |
| Les entrées Comptes et Références de l’administration ouvraient les mêmes panneaux dans le même ordre. | Le panneau choisi apparaît en tête, y compris sur téléphone. L’ordre des champs est testé sur les deux routes. |
| À 320 px, un état long pouvait réduire le libellé d’une activité à quelques lettres par ligne. Le journal et les références nécessitaient un défilement horizontal. | Les états sont disposés sous les opérations. Les tableaux métier présentent leurs valeurs avec les libellés de colonne sur petits écrans. La vue numérique du graphique reste un tableau compact. |
| La recherche rapide coupait son texte indicatif et le cadre de focus chevauchait le champ. | Libellé raccourci, focus autour du champ complet et bouton de fermeture accessible pendant le défilement de l’aide. Vérification visuelle du menu et des deux dialogues à 320 px. |
| WebKit déclenchait une erreur de boucle `ResizeObserver` pendant le redimensionnement du graphique. | Le tracé est reporté à la prochaine image, avec annulation lors d’un changement de page. Le test contrôle la largeur du SVG après redimensionnement. |
| Firefox en émulation tactile émettait des événements souris sans événement pointeur au survol. | La courbe gère les deux familles d’événements. La lecture d’une journée est testée à la souris, au clavier et par toucher émulé. |
| L’actualisation rendait de nouveau visibles les séries masquées. Les marqueurs des barres groupées se superposaient au centre. | La sélection est conservée lors d’une actualisation de la même période. Les marqueurs suivent leurs barres. Les valeurs du tableau et les deux totaux sont comparés à la réponse HTTP. |
| Le sélecteur de résultats médicaux de WebKit étendait la page à plus de 530 px sur un écran de 390 px. | La liste utilise la date et un numéro court. L’identifiant complet reste dans la fiche. Le test charge plusieurs résultats avant de réduire l’écran. |
| Une recherche avec empreinte pouvait renvoyer une erreur de saisie HTTP 422 parce que la route ne transmettait pas les profils de calibration au service. | La factory transmet les paramètres serveur à la recherche. Les modes visage, empreinte et combiné ont été exercés sur données synthétiques. En l’absence de configuration requise, le serveur renvoie HTTP 503 et laisse l’autorisation disponible. |

## Couverture des essais

- **Affichage.** Connexion, TOTP, cinq vues d’ensemble, activité récente et
  huit destinations métier. Chaque vue a été vérifiée à 320, 390, 768, 1 024
  et 1 366 px, en clair et en sombre. Cela représente 160 configurations par
  moteur. Le contrôle suit les erreurs JavaScript, la console, les requêtes
  et les débordements. Les captures Chromium ont servi à l’examen visuel.
- **Navigation.** Lien d’évitement, logo, menu réduit et volet mobile, onglets,
  historique, recherche par nom ou identifiant, raccourcis, fermeture par
  bouton, Échap et clic extérieur, déconnexion et retour après suspension.
- **Indicateurs.** Comparaison des totaux, des variations et des données
  quotidiennes. Essais sur 7 et 30 jours, série isolée, absence de données,
  échec de la requête d’état, interruption du chargement et nouvelle tentative.
- **Parcours métier.** Ajout et retrait de fichiers, formats invalides,
  remplacement de références, recherche autorisée, changement de résultat,
  deux décisions médicales, affichage et masquage du résumé fictif.
  Les annulations, suspensions, réactivations, révocations et suppressions
  portent exclusivement sur les objets jetables de la base de test.
- **Journal.** Pagination dans les deux sens, tri, filtres par action, cas,
  résultat et dates, intervalle inversé, réinitialisation et actualisation.

## Résultats et limites

Les commandes de reproduction sont dans le [guide](FRONTEND_GUIDE.md#vérifications).
Les [tests navigateur](../frontend/tests) sont séparés de la suite Python par défaut.

| Contrôle | Résultat |
| --- | --- |
| Python | 310 réussites et 2 tests sur visages réels ignorés |
| Node | 8 réussites |
| Playwright | 12 réussites sur 12, soit 4 scénarios par moteur sur Chromium, Firefox et WebKit |
| axe-core sous Chromium | Aucun écart détecté sur les neuf états contrôlés |
| Ruff, syntaxe JavaScript et vérification des différences Git | Aucune erreur relevée |

Les scénarios d’échec réseau et de session invalide provoquent volontairement
des erreurs afin de contrôler la reprise. Les vérifications automatisées
d’accessibilité ne constituent pas une certification. Les essais mobiles
utilisent des dimensions et des événements émulés. Aucun appareil physique
ni lecteur d’écran n’a été testé.

L’autorisation d’utiliser les deux jeux originaux reste à vérifier. Les tests
ne mesurent pas les performances des moteurs biométriques. La configuration
de test reste isolée du démarrage normal. Le [contrat de l’API](API_REFERENCE.md#disponibilité-des-recherches-par-empreinte)
précise les prérequis pour une recherche par empreinte.
