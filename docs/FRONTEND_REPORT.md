# BioMed-ID · Refonte du tableau de bord

**Mission 06 · 14 décembre 2026 · Simulation académique**

Après le TOTP, chaque utilisateur voit ses indicateurs, la période observée,
les opérations récentes et une action adaptée à son métier. La page est
servie par FastAPI. Les chiffres proviennent des tables métier ou du journal
autorisé, y compris lorsqu’ils valent zéro.

![Tableau de bord des urgences avec les indicateurs, les courbes quotidiennes, les services et les dernières opérations](screenshots/dashboard.png)

[Mode sombre et barres](screenshots/dashboard-sombre.png) · [Version mobile](screenshots/dashboard-mobile.png) · [Connexion](screenshots/connexion.png)

Dans cet exemple synthétique, les urgences ont créé **152 cas** en sept jours,
soit **18 de plus** que les sept jours précédents. Les **9 cas ouverts** sont
un état au moment de la consultation. Élargir la période modifie les totaux
et le graphique, tout en conservant cette distinction. La journée UTC en
cours est partielle. Les heures des opérations sont affichées en heure locale.

## Parcours des cinq rôles

| Écran | Question traitée par la vue d’ensemble | Passage à l’action |
| --- | --- | --- |
| [Enrôlement](screenshots/enrolement.png) | Combien de patients et de références ont été créés et combien restent actifs ? | Créer ou reprendre un patient, déposer ou retirer une capture, gérer les références du dernier enrôlement. |
| [Urgences](screenshots/urgence.png) | Combien de cas et de recherches, de cas ouverts et d’autorisations disponibles ? | Ouvrir un cas ou en reprendre un, actualiser l’autorisation et lancer une recherche autorisée. |
| [Médecin](screenshots/medecin.png) | Quelles décisions ai-je émises et lesquelles sont encore valides ? | Examiner un cas, justifier une recherche, puis motiver séparément l’accès au résumé fictif si le résultat le permet. |
| [Administration](screenshots/administration.png) | Quelles références ont été créées ou mises à jour et combien de comptes sont actifs ou suspendus ? | Préparer la gestion d’un compte ou d’une référence et confirmer la modification. |
| [Audit](screenshots/audit.png) | Quels sont les volumes de succès, refus, blocages et échecs ? | Filtrer le journal expurgé par date, action, résultat et texte. Vérifier le verdict d’intégrité calculé sur le serveur. |

L’enrôlement, les urgences et l’administration portent sur l’établissement
de la session. Le médecin consulte ses propres décisions dans cet établissement.
L’auditeur voit le journal global. Le graphique de l’auditeur sépare les
succès de toutes les autres issues, qui comprennent des étapes intermédiaires.

## Références et décisions de conception

| Référence étudiée | Application dans BioMed-ID |
| --- | --- |
| [Linear, organisation de l’interface](https://linear.app/now/behind-the-latest-design-refresh) et [Tableau, hiérarchie visuelle](https://help.tableau.com/current/blueprint/en-us/bp_visual_best_practices.htm) | La navigation reste en retrait. Les commandes de la page entourent le titre. Les quatre mesures guident la lecture avant le détail et le journal. |
| [Stripe, recherche du Dashboard](https://docs.stripe.com/dashboard/search) | Ctrl+K ou ⌘K ouvre les pages du rôle ou permet de saisir un identifiant exact. L’identifiant sélectionné n’est pas inscrit dans l’historique des pages. |
| [Vercel Analytics, filtres](https://vercel.com/docs/analytics/filtering) | Une période commune pilote les indicateurs temporels, la courbe et les opérations récentes. L’heure de mise à jour et le périmètre restent visibles. |
| [GitHub Primer, visualisation](https://primer.style/product/ui-patterns/data-visualization/) et [W3C, graphiques complexes](https://www.w3.org/WAI/tutorials/images/complex/) | Une série continue et une série en pointillés, deux marqueurs de légende, une infobulle par jour et un tableau numérique de substitution. Les barres permettent de comparer des volumes discrets. |
| [Vercel, interactions](https://vercel.com/design/guidelines) et [WCAG 2.2](https://www.w3.org/TR/WCAG22/) | Focus visible, volet mobile refermable, messages d’erreur avec reprise, touches de navigation du graphique et respect de la réduction des animations. |

La typographie Inter à chiffres tabulaires facilite l’alignement des valeurs.
Le bleu marine structure la navigation, le bleu indique l’action principale
et le turquoise distingue la seconde série. Un signe ou un texte complète
chaque état. Une hausse du volume d’urgences reste une variation neutre.
Les thèmes disposent de couleurs dédiées pour les surfaces, le texte et le
graphique. Les icônes et la police sont servies localement avec leurs licences
[Lucide](../frontend/assets/icons/LICENSE.txt) et [Inter](../frontend/assets/fonts/LICENSE.txt).

Le graphique SVG recalcule ses graduations avec la largeur disponible.
Les segments lissés restent entre les valeurs voisines. Le tableau donne les
comptages exacts par jour. À 390 px, les indicateurs passent en deux colonnes
et les lignes d’activité regroupent l’action, l’identifiant, l’heure et l’état.
Les animations accompagnent l’entrée d’une vue, le survol et l’actualisation.

## Prompts réutilisables pour les prochaines itérations

Les guides de [Vercel v0](https://vercel.com/blog/how-to-prompt-v0) et
[d’OpenAI sur la conception frontend](https://developers.openai.com/api/docs/guides/frontend-prompt)
ont guidé la formulation. Les trois exemples ci-dessous précisent le métier,
la décision attendue, les contraintes et une preuve vérifiable.

### 1. Hiérarchie et action principale

> Analyse d’abord les vues de BioMed-ID, le routeur et le contrat de
> `GET /dashboard/overview`. Un agent des urgences doit repérer les cas ouverts,
> les autorisations disponibles et le bouton de création dès son arrivée.
> Organise les autres indicateurs par période. Décline cette hiérarchie pour
> les quatre autres rôles avec les données permises par leur session. Garde
> les modules natifs et le français. Vérifie chaque action avec FastAPI et
> livre des captures synthétiques à 1 440 et 390 px.

### 2. Exploration des données

> À partir de `series` et `daily`, permets de comparer deux volumes sur 7 ou
> 30 jours UTC. Distingue les courbes même sans couleur. Affiche les valeurs
> exactes à la souris, au clavier et au toucher. Propose des barres et un
> tableau. Teste une semaine vide, une série masquée, une journée à zéro,
> un changement rapide de période et une panne réseau. Compare les totaux
> rendus aux réponses HTTP et préserve les filtres lors d’une nouvelle tentative.

### 3. Revue visuelle et fonctionnelle

> Parcours les cinq rôles sur une base synthétique isolée. Compare les
> captures claires, sombres et mobiles. Vérifie les libellés longs, le focus,
> la réduction des animations et la fermeture des dialogues. Contrôle le
> retour à la connexion en cas de session invalide. Corrige tout état vide
> qui persiste après un chargement réussi. Relance les tests existants et
> documente les écarts restants sans employer les jeux biométriques originaux.

## Intégration et contrôles

- Le [client Fetch](../frontend/assets/js/api.js) centralise la connexion,
  le TOTP, les envois multipart, les délais, les erreurs et les requêtes
  métier. La session reste en mémoire. Le thème est la seule préférence
  enregistrée dans le stockage local.
- Le [contrat HTTP](API_REFERENCE.md#tableau-de-bord) distingue les séries
  calendaires des compteurs instantanés. La santé des services est chargée
  séparément. Une erreur de santé laisse les indicateurs disponibles.
- Le médecin utilise `GET /emergencies/{case_id}/review` pour les résultats
  des recherches qu’il a autorisées sur le cas ouvert. L’accès au résumé fait
  l’objet d’une autre décision. Le candidat porte toujours la mention
  **Identité candidate non confirmée**. Le type de score est conservé.
- La vue d’ensemble affiche quatre opérations. L’explorateur filtre les huit
  plus récentes de la période. La base ne conserve que la dernière date de
  modification d’une référence. Le compteur de modifications porte donc sur
  les références concernées et ne retrace pas chaque transition.

## Résultats de validation

Le [rapport d’audit du tableau de bord](DASHBOARD_AUDIT.md) explique les
corrections effectuées sur les trois moteurs et les limites de la simulation.

| Vérification | Résultat et couverture |
| --- | --- |
| Suite Python du dépôt | 310 réussites, 2 tests de visages réels ignorés. Deux avertissements de dépréciation concernent OpenTelemetry et le client de test Starlette. |
| [Tests Node](../frontend/tests/frontend.test.mjs) | 8 réussites, dont les profils, les graduations et les segments du graphique. |
| [Tableau de bord](../frontend/tests/test_dashboard_ui.py) | Thèmes, concordance des totaux avec la réponse HTTP, courbes, barres, tableau, clavier, toucher émulé, recherche, filtres, absence de données, indisponibilité, reprise et retour après invalidation. |
| [Parcours des cinq rôles](../frontend/tests/test_workflows.py) | TOTP, fichier invalide et retrait, enrôlement, cas, recherches simple et combinée, décisions médicales, candidat, résumé, résultat inconclusif, administration, audit et déconnexion. |
| [Navigation](../frontend/tests/test_navigation.py) | Liens, raccourcis, menus, boîtes de dialogue, validation des formulaires, historique et onglets. |
| [Affichage](../frontend/tests/test_responsive.py) | Cinq largeurs et deux thèmes sur seize vues. Contrôles des débordements, des icônes et des erreurs de console et de réseau. |
| axe-core 4.14.1 | Aucune violation détectée sur les neuf états capturés avec les balises WCAG A et AA configurées dans le [test](../frontend/tests/browser_support.py). Ce contrôle automatisé ne certifie pas l’accessibilité. |
| Contrôles de code | Ruff sur les fichiers Python concernés, syntaxe des modules JavaScript et `git diff --check` réussis. |

Les tests navigateur démarrent FastAPI avec SQLite en mémoire. L’extraction
des deux modalités et les scores bruts sont simulés de façon déterministe. Les décisions
de fusion et les échanges HTTP passent par l’application. Les jeux originaux
de visages et d’empreintes restent exclus, leur autorisation étant à vérifier.
Les parcours ne valident ni la performance biométrique ni l’usage clinique.
Les essais utilisent Chromium, Firefox et WebKit avec des dimensions et des
interactions émulées. Les appareils physiques, Safari installé sur iOS et les
lecteurs d’écran restent à vérifier.

Le [guide frontend](FRONTEND_GUIDE.md#vérifications) documente les commandes
de reproduction et les prérequis pour régénérer les neuf captures.
