# Suivi de la reprise de baby-delivery

## Garde-fou pytest

- Les 31 fichiers d'UC-14 correspondaient à la sauvegarde SHA-256 avant intervention. La fixture `backend/tests/conftest.py` conserve la purge locale du journal d'audit et le remplacement des deux dépendances de session FastAPI. Les opérations de reconstruction et de nettoyage utilisent désormais une connexion vérifiée.
- `TEST_DB_MODE=unit` charge des paramètres fictifs et bloque les connexions SQLAlchemy avant le pilote. Ce mode refuse les tests hors de `tests/unit` et les tests qui demandent la préparation de la base. `TEST_DB_MODE=postgres` exige `TEST_DATABASE_URL` et `TEST_EXPECTED_CLUSTER_ID` avant le chargement de l'application. Les paramètres pytest ignorent le `.env` et désactivent la détection automatique des retards.
- La cible acceptée est `postgresql+psycopg` sur `127.0.0.1:55432`, base `fleet_test`, rôle `fleet_test_runner`, sans options d'URL. Les deux moteurs reçoivent la même URL. Le garde-fou bloque les paramètres de redirection avant le pilote, vérifie la base, le rôle, le port serveur et l'identifiant de cluster après connexion, puis revérifie l'identité sur la connexion des opérations destructives.
- **156 tests unitaires réussis**, dont **42 nouveaux cas de garde-fou**, **4 tests de sécurité**, **5 tests de tickets WebSocket** et **105 autres tests unitaires existants**. L'environnement isolé issu du verrou utilise Python 3.14.3. Le premier passage a révélé que le dialecte psycopg ajoute un contexte d'adaptation des types, que le contrôle initial refusait. Après prise en compte de ce paramètre local, la suite a réussi. L'avertissement de dépréciation SlowAPI sous Python 3.14 est toujours présent.
- Trois contrôles de collecte ont confirmé le refus du mode absent, de l'URL de test absente en mode PostgreSQL et des tests API en mode unitaire. Un contrôle supplémentaire avec pilote factice a confirmé que les deux moteurs sont bloqués avant l'appel à psycopg en mode unitaire.
- **Validation sur PostgreSQL en attente.** La fonction `fleet_test_guard.cluster_id()` devra être créée dans `fleet_test` par le propriétaire de confiance, dans un schéma protégé et avec un droit d'exécution limité au rôle de test. L'identifiant attendu est configuré dans le processus de test. Aucune commande SQL réelle, migration ou exécution de tests en base pendant cette intervention.

## Environnement PostgreSQL/PostGIS de recette

- Le contexte Docker `desktop-linux` héberge `baby-delivery-qa-db`, démarré depuis l'image locale `postgis/postgis:16-3.5` avec `--pull never`. Le volume `baby-delivery-qa-pgdata` est monté sur `/var/lib/postgresql/data`. Le seul port publié est `127.0.0.1:55432` vers `5432/tcp` dans le conteneur. PostgreSQL **16.9** répond depuis Windows et depuis le conteneur. L'identifiant de cluster relevé par `pg_control_system()` est `7713687120351879206`.
- `fleet_recipe`, créée depuis `template0` et détenue par `postgres`, contient zéro table applicative et PostGIS y est absent. Elle est réservée à la vérification Alembic. `fleet_test`, également créée depuis `template0`, contient zéro table applicative et **PostGIS 3.5.2** actif. Les contrôles ont exclu les objets appartenant à l'extension du comptage des tables applicatives.
- `fleet_test_runner` possède `fleet_test`. Les contrôles SQL confirment `CONNECT`, `USAGE` et `CREATE` dans le périmètre attendu et `USAGE` sur PL/pgSQL. Le rôle est sans `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION`, `BYPASSRLS` ni appartenance à un autre rôle. Les droits des bases accordés à `PUBLIC` ont été retirés sur cette instance. `PUBLIC` conserve l'usage du schéma `public`, sans droit de création. Une connexion TCP de `fleet_test_runner` à `fleet_recipe` a été refusée comme prévu. Les privilèges des fixtures ont été contrôlés par les catalogues, sans exécuter pytest.
- Les identifiants propres à la recette sont conservés sous `%LOCALAPPDATA%/baby-delivery-qa/` dans deux fichiers DPAPI liés au compte Windows courant. Le mot de passe d'amorçage Docker a été remplacé dans PostgreSQL avant la validation des connexions. Les secrets de connexion sont déchiffrés au besoin dans un processus dédié.
- Les 37 fichiers de la sauvegarde précédente et les 31 originaux d'UC-14 ont été vérifiés par SHA-256 avant la création. Le conteneur historique `fleet_db` est resté arrêté et son identifiant, ses horodatages, son montage et les métadonnées de `baby-delivery_pgdata` correspondent au relevé initial. Le service PostgreSQL natif est resté arrêté.
- Deux essais préparatoires se sont arrêtés sur le passage des arguments sous PowerShell. Le premier n'a créé aucune ressource. Le deuxième a laissé uniquement les deux fichiers DPAPI, qui ont été réutilisés pour la création réussie. Aucun nettoyage ni remplacement de ressource n'a été nécessaire.
- Pour redémarrer uniquement la recette, utiliser `docker --context desktop-linux start baby-delivery-qa-db`. Pour l'arrêter, utiliser `docker --context desktop-linux stop baby-delivery-qa-db`. Vérifier le port avec `docker --context desktop-linux port baby-delivery-qa-db 5432/tcp`.
- Le garde-fou pytest a depuis été éprouvé hors base. Après validation, installer la fonction d'identité dans `fleet_test` et vérifier les permissions et les refus sur PostgreSQL réel. Préparer ensuite la vérification Alembic sur `fleet_recipe`, puis les suites ciblées et complètes sur `fleet_test`.

## Stabilisation du 30 novembre 2026

- Sauvegarde créée à 00:41:46 (UTC+05:30) dans `C:/Users/HP/Desktop/projets/delivery-platform/backups/baby-delivery-avant-stabilisation-20261130-004146/`, depuis `main` au commit `047566995066a875eef02eeb611088473fb946e0`. L'inventaire `inventaire.json` recense les 31 fichiers d'UC-14, les deux Markdown de reprise, les deux PDF et les versions antérieures de `pyproject.toml` et `uv.lock`. Les **37 fichiers sur 37** correspondent à leurs originaux par SHA-256. Les chemins relatifs ont été conservés. La copie a utilisé la liste explicite des fichiers autorisés, qui exclut les fichiers d'environnement, les secrets, les venv et les caches.
- `pyproject.toml` déclare `pyjwt==2.15.1` et `pwdlib[argon2]==0.4.2` comme dépendances d'exécution. Le verrou contient ces deux versions et quatre dépendances indirectes, `argon2-cffi==25.1.0`, `argon2-cffi-bindings==26.2.0`, `cffi==2.1.1` et `pycparser==3.12`. Le contrôle du verrou a réussi à 85 paquets. uv a ajouté deux marqueurs de résolution autour de Python 3.15. Les versions déjà verrouillées ont toutes été conservées.
- La synchronisation verrouillée a installé **83 paquets** dans un nouvel environnement temporaire Windows sous CPython **3.14.3**, en mode hors ligne à partir du cache uv. `uv pip check` a confirmé leur compatibilité. Les imports de PyJWT, pwdlib, du module de sécurité et de FastAPI, le hachage et la vérification Argon2id et la génération OpenAPI (**49 chemins HTTP, 62 opérations**) ont réussi. Le venv du projet n'a pas été synchronisé.
- Pytest a réussi **4/4** tests de sécurité et **5/5** tests de tickets WebSocket. Les vérifications ont utilisé une configuration fictive, un dossier de travail sans `.env` et une garde interdisant la connexion à la BDD. **Zéro tentative de connexion** SQLAlchemy a été observée.
- L'accès au cache uv a d'abord été bloqué par le bac à sable. Les essais de téléchargement sans cache ont ensuite rencontré un refus réseau puis un délai d'attente PyPI. L'installation isolée depuis le cache a abouti. Le premier passage pytest s'est arrêté sur neuf erreurs de préparation dues au dossier temporaire par défaut inaccessible. La relance avec un `--basetemp` dédié a réussi sans modification de la configuration du projet ou des tests.
- Le blocage de reproductibilité lié aux dépendances d'authentification est levé pour l'environnement vérifié. La recette sur PostgreSQL/PostGIS, la migration réelle, les tests d'UC-14 en base et la suite complète restent à exécuter après validation.

## État au 29 novembre 2026

Le backend couvre l'essentiel des parcours de livraison. UC-13 est le dernier UC commité et UC-14 est en cours dans l'arbre de travail. La recette PostgreSQL/PostGIS est bloquée par l'indisponibilité de la base locale et du moteur Docker lors de l'audit. Aucun UC ne dispose encore de toutes les preuves de validation demandées. Le dossier web est vide et le code mobile reste à créer. La décision de stabiliser le backend avant les deux clients est validée.

- Branche `main`, alignée sur la référence locale `origin/main` au commit `0475669` du 24 novembre 2026, consacré au tableau de bord et aux exports UC-13. Le dernier état distant n'a pas été interrogé.
- Avant cette phase documentaire, 20 fichiers suivis étaient modifiés sans indexation. Ils touchent le routeur et deux endpoints, la configuration, la journalisation, le démarrage, les modèles, les services et la fixture pytest.
- Onze fichiers UC-14 étaient non suivis, dont l'endpoint `audit_logs.py`, le contexte de requête, le modèle, le repository, le schéma, le service, la migration `ad64a918b352`, le script de purge et trois modules de tests. Les deux PDF de référence étaient également non suivis.
- Le [cahier des charges](Cahier_des_charges_Gestion_Livraisons_Suivi_Flotte.pdf), la [décomposition des UC](Decomposition_Use_Cases_Plateforme_Livraisons.pdf) et les [instructions permanentes](../AGENTS.md) cadrent la reprise.

## Avancement des UC

**Implémenté** indique que le parcours principal est présent dans le code. **Partiellement implémenté** indique un écart fonctionnel ou de reproductibilité. **Testé** s'applique aux vérifications effectivement exécutées et précise leur portée. **Validé** exige toutes les preuves de recette de l'UC. **Bloqué** s'applique à une vérification qui dépend d'un prérequis indisponible. Un UC peut être implémenté avec certains tests réussis et sa recette bloquée.

L'avancement backend est **estimé à 87 %**. Les 15 UC ont le même poids. Les 12 UC avec parcours principal présent et recette incomplète valent 90 % chacun. Les trois UC partiels valent 80 %, 75 % et 65 %. La moyenne est de 86,7 %. Les pourcentages estiment l'implémentation et la colonne Tests indique les preuves disponibles.

| UC | État | Estimation | Fonctionnalités présentes | Tests et travail restant |
|---|---|---:|---|---|
| UC-00 | Implémenté | 90 % | Configuration, sessions PostgreSQL, santé HTTP et BDD, migrations, PostGIS | Santé HTTP testée. Réponse 503 confirmée sur cible indisponible. Recette PostGIS et migration réelle bloquées. Compléter l'exemple d'environnement. |
| UC-01 | Partiellement implémenté | 80 % | Login, profil, JWT, Argon2, rotation, logout, limitation et journalisation | Dépendances déclarées et installation isolée vérifiée. 4 cas sécurité réussis, 11 cas API en attente. Vérifier la rotation concurrente et préciser le comportement du jeton d'accès après logout. |
| UC-02 | Implémenté | 90 % | Comptes, désactivation, réinitialisation du mot de passe, rôles et contrôle d'accès | 13 cas comptes en attente. Vérifier la matrice des droits et la propriété des missions. |
| UC-03 | Implémenté | 90 % | Fiches et comptes livreurs, filtres, suspension, disponibilité, historique | 6 cas de téléphone réussis, 16 cas API en attente. Vérifier les changements de disponibilité pendant une affectation. |
| UC-04 | Implémenté | 90 % | Fiches et états des véhicules, capacité, immatriculation et historique | 5 cas d'immatriculation réussis, 17 cas API et 1 intégration en attente. Vérifier l'unicité et la disponibilité. |
| UC-05 | Implémenté | 90 % | Clients, adresses, coordonnées facultatives et archivage | 22 cas API et 4 cas de contraintes en attente. Vérifier les droits et les contraintes PostgreSQL. |
| UC-06 | Implémenté | 90 % | Création, référence, édition conditionnelle, filtres et annulation motivée | Tests de cycle partagés avec UC-08 réussis, 19 cas API et 1 cas de référence en attente. Traiter la limite de la référence à six chiffres. |
| UC-07 | Implémenté | 90 % | Affectation et désaffectation, disponibilité, verrous et index d'exclusivité | 23 cas API, 4 contraintes et 1 test de verrou en attente. Valider la concurrence et le besoin éventuel de créneaux futurs. |
| UC-08 | Implémenté | 90 % | Missions propres au livreur, démarrage, clôture, échec motivé et historique | 47 cas du cycle réussis, partagés avec UC-06, et 22 cas API en attente. Vérifier la clôture et la libération des ressources. |
| UC-09 | Partiellement implémenté | 75 % | Nom du réceptionnaire, signature PNG, photo, validation et stockage privé | 16 cas images, types et clés réussis. 16 cas API, 1 contrainte et 1 écriture de fichier en attente. Décider du commentaire, des justificatifs d'échec et de la conservation. |
| UC-10 | Implémenté | 90 % | GPS par lots idempotents, horodatage, précision, historique, géographie, fraîcheur et purge | 10 cas API et 3 cas d'intégration en attente. Vérifier PostGIS, la purge et la tolérance autour des missions. |
| UC-11 | Implémenté | 90 % | WebSocket personnel, tickets, instantané, diffusion, limites et revalidation | 10 cas hub et tickets réussis, 17 cas API en attente. Valider les positions périmées côté client et tenir compte de la limite à un processus. |
| UC-12 | Partiellement implémenté | 65 % | Notifications internes, états de lecture, événements et retards dédupliqués | 4 cas de tâche périodique réussis, 13 cas API et 7 cas intégration en attente. FCM reste à implémenter ou à reporter sur décision. |
| UC-13 | Implémenté | 90 % | Statuts, taux de réussite, disponibilité, retards, échecs, rapports et exports CSV/PDF | 19 cas d'export réussis, 18 cas API en attente. Valider les agrégats et les droits sur les données de recette. |
| UC-14 | Implémenté, travail local | 90 % | Traces des connexions, administration, affectations et lectures sensibles, consultation admin, corrélation et purge | 2 cas de contexte réussis et 401 anonyme observé. 8 cas API et 4 cas d'immutabilité en attente. Vérifier la migration, l'atomicité et les privilèges SQL de purge. |

## Tests et migrations vérifiés lors de l'audit

- **367 cas collectés**, dont 114 unitaires, 227 API et 26 intégration. **114 réussis**, dont 113 unitaires et le test de santé HTTP. **0 échec, 253 non exécutés**, dont 226 cas API, 26 intégrations et le test qui écrit un fichier. Le passage ciblé a neutralisé en mémoire le chemin temporaire et désactivé le cache pytest. SlowAPI émet un avertissement de dépréciation sous Python 3.14.
- Démarrage en mémoire avec une configuration fictive et la tâche de retards désactivée. Santé HTTP, documentation et OpenAPI répondaient 200. OpenAPI comptait 49 chemins HTTP et 62 opérations. L'audit anonyme répondait 401 et la santé BDD répondait 503 sur la cible volontairement indisponible.
- `uv lock --check --offline` et `uv pip check` ont réussi. Le venv local contient PyJWT 2.15.1, pwdlib 0.4.2 et argon2-cffi 25.1.0. Les dépendances correspondantes sont absentes du manifeste et du verrou.
- Alembic a affiché une chaîne linéaire de 16 révisions, dont trois sans opération, de `6bb73ae3db76` à la tête locale `ad64a918b352`. `alembic upgrade head --sql` a généré le SQL avec PostGIS et les déclencheurs du journal. La révision appliquée sur la base habituelle reste inconnue. La migration sur une base vide reste à tester.
- La connexion locale ne répondait pas à `pg_isready` (code 2), le service Windows PostgreSQL 18 était arrêté et Docker était indisponible. Compose prévoit PostgreSQL 16 et PostGIS 3.5. La version et le mode d'exécution réellement utilisés restent à identifier.
- Les fixtures créent et suppriment les tables de `fleet_test`, calculée à partir du serveur configuré. Le test de santé BDD utilise directement le moteur configuré. La validation Alembic exige une base indépendante de celle des fixtures.

## Anomalies et dette

| Priorité | Constat |
|---|---|
| Élevée | Les résultats sur base réelle manquent pour les migrations, l'immutabilité, la concurrence, les contrôles d'accès et PostGIS. Le login local écrit dans la nouvelle table d'audit. |
| Élevée | La rotation des refresh tokens effectue une lecture puis une révocation. Vérifier la garantie d'usage unique sous concurrence. Contrôler aussi les privilèges qui distinguent le rôle API du rôle de purge d'audit. |
| Moyenne | Les workflows CI sont vides, le fichier d'environnement exemple est incomplet, le temps réel est limité à un processus et la référence de livraison est bornée par son format. |
| Faible | Doublons dans `setup_logging`, la fixture `client` et l'import FastAPI. Espace final relevé par `git diff --check`. README backend et README des migrations vides. |

## Décisions à confirmer

- Preuves qui permettent la clôture, traitement du commentaire et des justificatifs d'échec, durée et procédure de suppression des fichiers.
- Replanification après échec, éventuels états terrain « en route » et « arrivée », et besoin de réserver des créneaux futurs.
- Tolérance GPS autour des missions et durées de rétention. Le code part de 30 jours pour le GPS, 90 pour les notifications et 365 pour le journal.
- Canaux de notification et périmètre FCM, définition des instantanés de disponibilité et contrat `/missions` à documenter pour les clients.
- Cible de déploiement, sauvegarde et restauration et, le cas échéant, stratégie de diffusion WebSocket avec plusieurs processus.

## Prochaine intervention proposée

Les étapes 5 à 7 restent soumises à validation. Sauf mention contraire, les commandes uv et Alembic partent de `backend/`. Pour Alembic, injecter la cible `fleet_recipe` dans un processus dédié. Pour pytest en base, utiliser `TEST_DB_MODE=postgres`, `TEST_DATABASE_URL` et `TEST_EXPECTED_CLUSTER_ID` dans un autre processus. Utiliser les identifiants DPAPI du rôle prévu sans inclure de mot de passe dans les arguments ou les sorties.

Les étapes 1 à 4 du plan général sont achevées. La recette est déployée séparément sur `127.0.0.1:55432`. Avant les premiers tests en base, valider le garde-fou sur PostgreSQL réel après installation de la fonction d'identité.

### 5. Vérifier Alembic sur la base de migrations

- **Objectif.** Prouver que les révisions créent le schéma de recette, dont PostGIS et le journal.
- **Commandes envisagées.** Avec `DATABASE_URL` vers `fleet_recipe`, contrôler `uv run --locked alembic heads`, `history` et `current`, puis exécuter `uv run --locked alembic upgrade head` après autorisation. Relever `alembic current`, `alembic check`, `SELECT PostGIS_Full_Version()` et vérifier la table et les déclencheurs d'audit. Vérifier aussi les privilèges distincts de l'API et de la maintenance pour la purge.
- **Fichiers.** `alembic.ini`, `migrations/env.py`, `migrations/versions/` et `app/models/audit_log.py`.
- **Risque.** Une génération SQL seule ne prouve pas l'application ni les droits. Examiner les éventuels écarts de métadonnées avant toute modification de migration.
- **Réussite.** Base vide migrée jusqu'à `ad64a918b352`, PostGIS opérationnel et contrôles du journal concluants. Tout écart de schéma reste explicite avant validation.

### 6. Exécuter UC-14 et les régressions ciblées

- **Objectif.** Valider le journal et vérifier les parcours dont les transactions enregistrent maintenant une trace.
- **Commandes envisagées.** Après validation du garde-fou réel, configurer le mode PostgreSQL et `TEST_DATABASE_URL` vers `fleet_test`, puis exécuter `uv run --locked pytest -q tests/api/test_audit_logs.py tests/integration/test_audit_immutability.py tests/unit/test_request_context.py`. Puis exécuter `uv run --locked pytest -q tests/api/test_auth.py tests/api/test_users.py tests/api/test_drivers.py tests/api/test_vehicles.py tests/api/test_customers.py tests/api/test_addresses.py tests/api/test_deliveries.py tests/api/test_assignments.py tests/api/test_missions.py tests/api/test_reports.py tests/api/test_locations.py tests/api/test_proof_files.py`.
- **Fichiers.** `tests/conftest.py`, modules de tests cités, `app/api/v1/endpoints/audit_logs.py`, `app/services/audit_service.py` et services instrumentés.
- **Risque.** Les fixtures éprouvent le schéma créé depuis les modèles. Les résultats de l'étape Alembic et du contrôle des privilèges sur `fleet_recipe` restent nécessaires en complément.
- **Réussite.** Droits de consultation, traces et rollback atomiques, absence de secrets dans les détails testés, protections d'immutabilité et régressions vérifiées.

### 7. Exécuter toute la suite et consigner le résultat

- **Objectif.** Établir une référence de recette globale après les tests ciblés.
- **Commandes envisagées.** Vérifier à nouveau la cible locale de recette, puis exécuter `uv run --locked pytest -q` en mode PostgreSQL avec `TEST_DATABASE_URL` vers `fleet_test`. Depuis la racine, vérifier ensuite `git diff --check` et `git status --short`.
- **Fichiers.** `backend/tests/`, `docs/PROGRESS.md` et les fichiers identifiés par d'éventuels échecs.
- **Risque.** Une suite verte sur les métadonnées n'établit pas à elle seule la migration du schéma réel. Conserver les résultats des deux parcours et les limites de vérification.
- **Réussite.** Bilan chiffré, écarts consignés et critères de validation documentés. Présenter le résultat et attendre la validation avant tout commit ou passage au prochain UC.

Après cette intervention, valider le socle métier dans l'ordre UC-00 → UC-01 → UC-02 → UC-03/04/05 → UC-06 → UC-07 → UC-08. Poursuivre les décisions et recettes d'UC-09, UC-10 → UC-11, UC-12 et UC-13, avec validation avant chaque nouveau périmètre.

## Historique

| Intervention | Résultat |
|---|---|
| Phase 1 — Audit | Lecture des deux référentiels et du dépôt, état des UC/RG, vérifications hors base, 114 succès sur 367 cas collectés et recette PostgreSQL bloquée. Aucun changement. |
| Phase 2 — Configuration de la reprise | Création d'`AGENTS.md` et de ce suivi. Plan de stabilisation préparé, en attente de validation avant toute mise en œuvre. |
| Phase 3 — Sauvegarde et reproductibilité | 37 copies vérifiées par SHA-256, dépendances d'authentification ajoutées, installation isolée réussie, 9 tests unitaires réussis sans BDD. Prochaine étape soumise à validation, identifier la cible PostgreSQL/PostGIS. |
| Phase 3 — Recette PostgreSQL/PostGIS | Conteneur et volume dédiés créés, `fleet_recipe` vide et `fleet_test` avec PostGIS 3.5.2. Accès de `fleet_test_runner` vérifié et refus confirmé sur `fleet_recipe`. Garde-fou pytest à valider avant les opérations destructives. |
| Phase 3 — Garde-fou pytest | 42 nouveaux cas unitaires et 114 cas existants réussis. Les refus de lancement et le blocage des deux moteurs hors BDD ont été confirmés. Validation PostgreSQL et Alembic en attente. |
