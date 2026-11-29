# Instructions du projet baby-delivery

## Contexte et références

La plateforme centralise la planification, l'affectation, l'exécution et le suivi des livraisons et de la flotte. L'administrateur gère les comptes et l'audit, le gestionnaire organise les opérations et le livreur exécute ses missions, envoie ses positions autorisées et fournit les preuves demandées.

- [Cahier des charges fonctionnel et technique](docs/Cahier_des_charges_Gestion_Livraisons_Suivi_Flotte.pdf)
- [Décomposition et critères de validation des UC](docs/Decomposition_Use_Cases_Plateforme_Livraisons.pdf)
- [Suivi du projet et reprise de session](docs/PROGRESS.md)

Au début de chaque intervention, lire le suivi, vérifier l'état Git local et examiner le code et les sections pertinentes des référentiels. Si un écart apparaît entre le code et une exigence, le signaler et soumettre la décision au porteur du projet.

## Architecture et conventions

- Le backend utilise Python 3.14, FastAPI et uv. L'API HTTP et le WebSocket sont versionnés sous `/api/v1`.
- PostgreSQL/PostGIS assure la persistance. SQLAlchemy utilise des sessions synchrones et Alembic gère les migrations. Pydantic et pydantic-settings valident les données et la configuration.
- Dans `backend/app/`, les modèles décrivent la persistance, les schémas définissent les entrées et sorties, les repositories portent les requêtes, les services appliquent les règles métier et gèrent les transactions. Les endpoints valident les requêtes, appellent les services et renvoient les réponses. Enregistrer les routes dans `app/api/v1/router.py`.
- `app/core/` contient la configuration, la connexion, la sécurité et la journalisation. `app/websocket/` gère le temps réel, `app/tasks/` les traitements périodiques et `app/integrations/` le stockage privé des fichiers.
- L'authentification utilise PyJWT, pwdlib avec Argon2 et SlowAPI pour la limitation des connexions. La géographie utilise GeoAlchemy2 et psycopg. Pillow sert à la validation des images et ReportLab à l'export PDF. Utiliser le manifeste et le verrou pour les versions déclarées et consulter le suivi pour les écarts constatés.
- Les migrations sont dans `backend/migrations/`, les scripts d'exploitation dans `backend/scripts/` et les tests pytest dans `backend/tests/{unit,integration,api}/`. Compose configure PostgreSQL/PostGIS. Les spécifications et le suivi se trouvent dans `docs/`.
- Reprendre le nommage et la langue du code voisin. Conserver notamment les noms de statuts métier déjà exposés par l'API et les schémas d'entrée et de sortie distincts.
- Stabiliser le backend avant de commencer les clients React web et React Native mobile. Conserver l'architecture et les bibliothèques existantes. Justifier et soumettre tout changement de ce périmètre.

## Cas d'utilisation

| UC | Parcours | Prérequis dans la décomposition |
|---|---|---|
| UC-00 | Socle backend, configuration, base, migrations et santé | Initialisation du projet |
| UC-01 | Authentification, profil, renouvellement et déconnexion | UC-00 |
| UC-02 | Comptes et rôles, contrôle des accès | UC-01 |
| UC-03 | Livreurs et disponibilité | UC-02 |
| UC-04 | Véhicules et disponibilité | UC-02 |
| UC-05 | Clients et adresses | UC-02 |
| UC-06 | Création, modification et annulation des livraisons | UC-05 |
| UC-07 | Affectation et désaffectation d'un livreur et d'un véhicule | UC-03, UC-04, UC-06 |
| UC-08 | Exécution des missions et historique des statuts | UC-07 |
| UC-09 | Preuves de livraison | UC-08 |
| UC-10 | Envoi et consultation des positions GPS | UC-08 |
| UC-11 | Suivi de flotte en temps réel via WebSocket | UC-10 |
| UC-12 | Notifications internes et push FCM | UC-08 |
| UC-13 | Tableau de bord et rapports | UC-08 |
| UC-14 | Journal d'audit des opérations sensibles | UC-01 |

## Règles de gestion

| Règle | Exigence |
|---|---|
| RG-01 | Chaque livraison possède une référence unique et un statut courant. |
| RG-02 | Affecter une livraison uniquement à un livreur actif et disponible. |
| RG-03 | Utiliser un véhicule actif et disponible au moment de l'affectation. |
| RG-04 | Empêcher qu'une ressource soit affectée à deux missions incompatibles sur la même période. |
| RG-05 | Horodater chaque changement important de statut et l'attribuer à un utilisateur ou à un processus identifié. |
| RG-06 | Exiger les informations de clôture définies par l'organisation pour passer à `LIVREE`, dont la preuve si elle est obligatoire. |
| RG-07 | Exiger un motif pour chaque échec ou annulation. |
| RG-08 | Horodater chaque position GPS et l'associer à un utilisateur authentifié. Le suivi hors mission est désactivé par défaut et toute exception nécessite une décision explicite. |
| RG-09 | Signaler les positions GPS qui ont perdu leur caractère récent. |
| RG-10 | Limiter le livreur à ses propres missions, sauf rôle spécifique accordant davantage de droits. |
| RG-11 | Journaliser les opérations sensibles. |
| RG-12 | Définir les règles de conservation et de suppression avant la mise en production. |

Le cycle de vie est contrôlé côté API. `EN_ATTENTE` peut passer à `AFFECTEE` ou `ANNULEE`. `AFFECTEE` peut passer à `EN_COURS`, revenir à `EN_ATTENTE` ou devenir `ANNULEE`. `EN_COURS` peut passer à `LIVREE` ou `ECHEC`. Le code traite actuellement ces deux états et `ANNULEE` comme finaux. Toute évolution, notamment la replanification après `ECHEC`, exige une décision métier.

## Méthode pour chaque UC

1. Analyser le besoin fonctionnel et les critères de recette.
2. Identifier les règles de gestion applicables et les UC prérequis.
3. Examiner le code, les migrations et les tests existants.
4. Consulter la documentation officielle des technologies nécessaires.
5. Proposer une approche technique et expliquer les choix.
6. Identifier les fichiers à créer ou modifier et l'impact sur les parcours existants.
7. Attendre la validation du porteur du projet avant de commencer l'implémentation.
8. Implémenter par petites étapes, selon les besoins de l'UC, du modèle et de la migration jusqu'aux schémas, repositories, services et endpoints.
9. Écrire et exécuter les tests nécessaires avec pytest.
10. Vérifier les critères de recette et indiquer ce qui a été exécuté ou reste à vérifier.
11. Actualiser `docs/PROGRESS.md` avec les résultats, les décisions et la prochaine étape.
12. Proposer un commit après validation de l'UC. Attendre l'accord avant de le créer.

Un UC est validé lorsque les preuves couvrent les routes dans la documentation interactive ou le contrat WebSocket, les règles métier, les réponses `401`/`403`, les migrations applicables sur base vide et la protection des secrets. Vérifier aussi que `.env.example` décrit les paramètres nécessaires. Aucun passage automatique à l'UC suivant.

## Collaboration

- Communiquer en français. Expliquer les concepts au moment où ils interviennent, le rôle des fichiers modifiés et les raisons des choix de bibliothèques ou d'approches.
- Présenter les alternatives pertinentes et leurs conséquences lorsqu'un choix reste ouvert. Décomposer les travaux complexes pour permettre une validation progressive.
- Garder les changements ciblés, expliqués et lisibles. Reprendre la langue et les conventions du code en place.

## Sécurité et interventions sur le dépôt

- Protéger les secrets dans la configuration locale. Les sorties, journaux, exemples et commits doivent rester exempts de mots de passe, jetons, clés et URL de connexion avec identifiants.
- Utiliser une instance de test isolée. Vérifier l'hôte, le port, la base résolue et le rôle avant les migrations ou les tests destructifs. Vérifier à la fois la base de configuration directe et la cible `fleet_test` imposée par les fixtures. Toute suppression ou réinitialisation de base nécessite une autorisation.
- Préserver les modifications locales et les fichiers non suivis. `git reset --hard` et `git clean` nécessitent une autorisation explicite. Attendre la validation avant tout commit ou push.
- Justifier tout ajout de dépendance et attendre son autorisation. Utiliser uv pour le manifeste et le verrou, avec le groupe de développement pour les dépendances de test.
- Garder la refactorisation dans le périmètre validé. Appuyer toute déclaration de fin d'UC par les résultats de recette et consigner les blocages dans le suivi.
