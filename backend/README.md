# Backend baby-delivery

Le backend utilise Python 3.14, uv, Alembic et PostgreSQL/PostGIS. Exécuter les commandes de cette page depuis `backend/`. Préparer l'environnement Python avec `uv sync --locked`.

## Bases et environnements

| Base | Usage | Conditions |
|---|---|---|
| `fleet_db` | Développement | Conserver son instance, son volume et ses identifiants à part. |
| `fleet_recipe` | Recette des migrations Alembic | Base séparée. Pour valider une installation depuis zéro, laisser Alembic installer PostGIS. |
| `fleet_test` | Tests pytest avec PostgreSQL | Base jetable sur l'instance de recette, PostgreSQL 16 avec PostGIS déjà actif. Le rôle `fleet_test_runner` doit pouvoir créer et supprimer ses propres tables. |

Le garde-fou attend l'instance de recette sur `127.0.0.1:55432` et le port PostgreSQL interne `5432`. Réserver le rôle `postgres` de cette instance à l'administration. Préparer `fleet_test_runner` sans privilège administratif ni appartenance à un autre rôle, sans accès à la base de développement, et limiter sa connexion à `fleet_test` dans le cluster de recette. Installer PostGIS dans `fleet_test` en tant qu'administrateur avant de lancer les tests.

Alembic utilise une variable `DATABASE_URL` temporaire, limitée à son processus et pointant vers `fleet_recipe`. Les tests utilisent les variables dédiées ci-dessous.

## Installer la fonction d'identité

Vérifier indépendamment l'instance de recette, son stockage et son port. Relever son identifiant de cluster depuis un canal d'administration de confiance avec `SELECT system_identifier::text FROM pg_catalog.pg_control_system();`. Conserver cette valeur dans la configuration locale de recette. L'identifiant attendu doit être établi avant l'installation.

Sur `fleet_test`, le rôle `postgres` de recette installe une fonction qui retourne uniquement cet identifiant. L'exemple utilise une valeur fictive. Remplacer cette valeur par l'identifiant déjà vérifié, puis saisir le mot de passe à l'invite de psql ou utiliser le mécanisme local d'authentification approuvé.

```powershell
$env:TEST_EXPECTED_CLUSTER_ID = '123456789'
psql -X -h 127.0.0.1 -p 55432 -U postgres -d fleet_test -v ON_ERROR_STOP=1 -v "expected_cluster_id=$env:TEST_EXPECTED_CLUSTER_ID" -f scripts/install_test_db_guard.sql
```

Le script vérifie la base, le rôle de connexion et le cluster avant toute création. Le schéma appartient à `postgres`. Le rôle de test peut y appeler `fleet_test_guard.cluster_id()` et les droits de `PUBLIC` sont retirés dans la même transaction. Une réexécution accepte l'installation conforme. Si la définition ou les droits divergent, le script s'arrête et il faut examiner l'écart avant toute intervention.

## Lancer pytest

- `TEST_DB_MODE` sélectionne explicitement `unit` ou `postgres`.
- `TEST_DATABASE_URL` est obligatoire en mode `postgres`. Utiliser le dialecte `postgresql+psycopg`, l'hôte `127.0.0.1`, le port `55432`, la base `fleet_test` et le rôle `fleet_test_runner`. Encoder le mot de passe comme composant d'URL. Les paramètres de requête sont refusés.
- `TEST_EXPECTED_CLUSTER_ID` est obligatoire en mode `postgres`. Utiliser l'identifiant établi lors de la configuration de la recette.

Pour les tests unitaires hors base, dans un processus PowerShell dédié :

```powershell
$env:TEST_DB_MODE = 'unit'
uv run --locked pytest -q tests/unit
```

Pour les tests PostgreSQL, ouvrir un autre processus dédié et charger les valeurs de recette. La chaîne ci-dessous est un exemple fictif. En pratique, injecter le secret depuis un coffre local ou un lanceur approuvé et ne pas afficher l'URL.

```powershell
$env:TEST_DB_MODE = 'postgres'
$env:TEST_DATABASE_URL = 'postgresql+psycopg://fleet_test_runner:fictif@127.0.0.1:55432/fleet_test'
$env:TEST_EXPECTED_CLUSTER_ID = '123456789'
uv run --locked pytest -q tests/integration
uv run --locked pytest -q -ra --tb=short -p no:cacheprovider tests
```

Les fixtures reconstruisent et suppriment les tables applicatives sur `fleet_test`. Le garde-fou charge la configuration avant l'application, désactive la tâche de retards et vérifie les deux moteurs SQLAlchemy. Il vérifie la cible avant l'appel au pilote et l'identité renvoyée par PostgreSQL, puis revérifie les connexions utilisées pour les opérations destructives. Le mode unitaire bloque l'accès au pilote et refuse les tests qui exigent la base.

Ces contrôles couvrent les moteurs SQLAlchemy chargés par pytest dans ce projet. Un client SQL externe ou un futur accès direct au pilote exige sa propre protection. Une copie physique peut conserver l'identifiant du cluster. Conserver le contrôle indépendant du conteneur, du volume et des privilèges. La suite pytest construit les tables via les modèles. La recette Alembic sur `fleet_recipe` vérifie séparément la chaîne des migrations.

## Journal d'audit

`GET /api/v1/audit-logs` est réservé aux administrateurs. PostgreSQL génère `created_at` avec `now()`, l'heure de début de la transaction. `statement_timestamp()` indiquerait le début de l'instruction et `clock_timestamp()` donnerait l'heure courante, qui peut changer pendant une instruction. Les filtres acceptent des dates avec fuseau et incluent les deux bornes.

Le tri par horodatage décroissant puis identifiant décroissant stabilise l'ordre sur un jeu de données figé. Avec `limit` et `offset`, une insertion ou une suppression entre deux appels peut décaler les pages et entraîner des doublons ou des omissions.

Le journal enregistre l'acteur et un identifiant de requête généré par l'API. Les nouvelles lignes ne collectent pas l'IP et le champ `ip` de la réponse reste présent avec la valeur `null`, y compris pour les lignes anciennes. Les détails autorisés dépendent de l'action. Les autres valeurs sont écartées avant l'écriture et lors de la lecture.

Le journal SQL ne dépend pas des en-têtes de proxy. D'autres usages de `request.client`, dont les logs d'authentification et la limitation des requêtes, restent soumis à la configuration du serveur. Pour un déploiement derrière un proxy, limiter `--forwarded-allow-ips` aux proxys réellement maîtrisés et empêcher le contournement du proxy par accès direct au serveur applicatif. Sans proxy de confiance, désactiver l'interprétation des en-têtes transférés avec `--no-proxy-headers`.

### Conservation des sauvegardes

La politique prévue pour la base active est une purge quotidienne après 365 jours, avec durée modifiable uniquement par un administrateur technique et une trace pour chaque purge effective. Les sauvegardes et archives suivent une politique distincte. Avant la mise en production, fixer leurs durées de conservation, les accès et la procédure d'expiration des copies. Lors d'une restauration, prévoir la remise en application de la politique de rétention avant la remise en service.

### Rôles PostgreSQL et migration du journal

La révision `e2c7a4b1d609` exige PostgreSQL 16 et des identités distinctes. Appliquer le moindre privilège à chaque connexion.

| Identité | Rôle |
|---|---|
| `fleet_owner` (`NOLOGIN`) | Possède la table, sa séquence, le déclencheur et la politique protégée. |
| `fleet_migrator` | Compte de déploiement. Prend explicitement les identités requises pour créer les objets. Réserver ce compte à l'administration technique. |
| `fleet_api` | Lecture et insertion sur les colonnes prévues du journal, avec `USAGE` sur la séquence. Les droits des autres tables sont dans `scripts/grant_fleet_api.sql`. |
| `fleet_audit_maintenance` | Compte du futur lanceur de purge. Pour le journal, il reçoit uniquement `USAGE` sur le schéma privé et `EXECUTE` sur la fonction. |
| `fleet_audit_executor` (`NOLOGIN`) | Propriétaire de la fonction `SECURITY DEFINER`. Lit la politique et les horodatages, supprime les lignes expirées et insère leur trace. |
| `fleet_test_runner` | Reconstruit les tables uniquement sur le `fleet_test` protégé. Ce rôle reste indépendant du déploiement Alembic. |

`session_user` désigne l'identité authentifiée et `current_user` l'identité qui porte les droits courants. Dans `audit_maintenance.purge_expired()`, `SECURITY DEFINER` fait de `fleet_audit_executor` le `current_user` pendant l'appel. Le déclencheur vérifie cette identité. Il refuse aussi qu'un autre rôle insère une trace `AUDIT_PURGED`. La fonction qualifie ses objets, fixe son `search_path` à `pg_catalog, pg_temp` et refuse un seuil fourni par l'appelant. Les protections supposent que les comptes propriétaires et d'administration restent maîtrisés. Un superutilisateur ou le propriétaire des objets peut modifier les protections.

#### Provisionnement administratif

Avec `psql -X -v ON_ERROR_STOP=1`, un administrateur vérifie l'identité du serveur et les rôles existants. Sur un cluster neuf, il crée les identités suivantes, puis configure les identifiants des comptes de connexion via le mécanisme de secrets approuvé. Ces commandes s'exécutent une fois par cluster.

```sql
CREATE ROLE fleet_owner NOLOGIN;
CREATE ROLE fleet_migrator LOGIN;
CREATE ROLE fleet_api LOGIN;
CREATE ROLE fleet_audit_maintenance LOGIN;
CREATE ROLE fleet_audit_executor NOLOGIN;
GRANT fleet_owner, fleet_audit_executor TO fleet_migrator
    WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;
```

Préparer la base avec `fleet_owner` comme propriétaire sur une installation neuve, puis installer PostGIS avec le compte administrateur. Réserver `CONNECT` à `fleet_migrator`, `fleet_api` et `fleet_audit_maintenance` en plus des administrateurs autorisés. Dans cette base, retirer `CREATE` sur `public` à `PUBLIC`, accorder `USAGE` sur ce schéma à l'API et à l'exécuteur, et vérifier que `fleet_owner` peut y créer les objets. Sur une base déjà migrée, l'administrateur prépare l'adoption de la table, de sa séquence liée, de la fonction de déclenchement et de `alembic_version` par `fleet_owner`, et vérifie ses droits de création de schéma. Vérifier les ACL existantes et les appartenances avant la bascule. La migration refuse les appartenances, ACL par défaut, délégations ou déclencheurs historiques inattendus.

Appliquer les migrations avec `DATABASE_URL` injectée pour `fleet_migrator` et `PGOPTIONS='-c role=fleet_owner'` dans un processus dédié. Exécuter `alembic upgrade head` et `alembic check`, puis faire appliquer `scripts/grant_fleet_api.sql` par le propriétaire des tables métier. Déployer l'API avec `fleet_api` et sans le réglage de rôle de migration. Les purges GPS et notifications restent des tâches distinctes. Ne leur attribuer aucun privilège sur le journal.

La migration verrouille le journal, suspend son déclencheur de modification, met uniquement les IP historiques à `NULL`, puis rétablit et renforce les protections dans la même transaction. Une contrainte interdit les futures IP non nulles. L'effacement est irréversible. Le downgrade est explicitement refusé car il rétablirait l'ancien mécanisme de purge. En cas de correction, prévoir une nouvelle migration.

La politique protégée démarre à 365 jours et accepte de 1 à 36 500 jours. Seul le propriétaire, par le compte technique autorisé, peut la modifier. La fonction renvoie le nombre supprimé, sous forme de `bigint`. Elle utilise l'heure PostgreSQL de l'instruction et le fuseau UTC, supprime strictement avant le seuil et inscrit `AUDIT_PURGED` seulement si le nombre est positif. Le verrou transactionnel sérialise les purges et le rollback annule la suppression et sa trace. Utiliser une transaction courte en isolation `READ COMMITTED`. Sous isolation supérieure, traiter les éventuelles erreurs de sérialisation côté lanceur.

#### Lancement de la purge quotidienne

Après le provisionnement et la migration documentés ci-dessus, exécuter depuis `backend/` la commande `uv run --locked python -m scripts.purge_audit`. Injecter `AUDIT_MAINTENANCE_DATABASE_URL` dans le processus dédié. L'exemple suivant omet le mot de passe.

```text
postgresql://fleet_audit_maintenance@db.example:5432/fleet_example
```

Le compte `fleet_audit_maintenance` reçoit le droit de connexion, l'usage du schéma privé et l'exécution de la fonction. Les identifiants peuvent être fournis par un fichier protégé via `PGPASSFILE` ou par le coffre qui injecte l'URL. Le lanceur n'utilise pas `DATABASE_URL` et n'accepte aucun argument de rétention.

- **Windows** — Dans le Planificateur de tâches, créer une tâche quotidienne à 02 h 00, avec le compte technique et le dossier `backend/` comme répertoire de départ. Configurer l'action avec le chemin du Python du venv et les arguments `-m scripts.purge_audit`. En cas d'injection par un lanceur PowerShell, transmettre le code avec `exit $LASTEXITCODE`.
- **Linux** — Exemple crontab sous le compte technique, avec un fichier de mots de passe lisible uniquement par ce compte.

```cron
0 2 * * * cd /srv/baby-delivery/backend && AUDIT_MAINTENANCE_DATABASE_URL=postgresql://fleet_audit_maintenance@db.example:5432/fleet_example PGPASSFILE=/srv/secrets/audit.pgpass /srv/baby-delivery/backend/.venv/bin/python -m scripts.purge_audit
```

L'heure de déclenchement utilise le fuseau du planificateur. Surveiller la dernière exécution, le nombre supprimé et le code de sortie. Un code nul confirme le commit, y compris lorsqu'il n'y a aucune ligne expirée. Une erreur avant le commit laisse la transaction non validée. Si la connexion tombe pendant le commit, consulter les traces `AUDIT_PURGED` et l'état de la base une fois reconnecté. Le résultat peut avoir été validé par le serveur avant la coupure. Corriger l'incident puis relancer. La nouvelle exécution ne crée une trace que si elle supprime effectivement des lignes. La section « Conservation des sauvegardes » couvre les copies historiques séparément.

#### Recette indépendante du schéma migré

Environnement proposé, à créer après autorisation. Utiliser le conteneur `baby-delivery-audit-validation-db`, le volume `baby-delivery-audit-validation-pgdata`, l'image locale `postgis/postgis:16-3.5` et `127.0.0.1:55434` vers le port interne `5432`. Vérifier avec `docker inspect`, `docker volume inspect` et un contrôle de disponibilité du port que les noms et le port sont libres. Vérifier l'image locale et créer le conteneur sans téléchargement.

```powershell
docker --context desktop-linux run -d --pull never --name baby-delivery-audit-validation-db `
  --publish 127.0.0.1:55434:5432 `
  --mount type=volume,source=baby-delivery-audit-validation-pgdata,target=/var/lib/postgresql/data `
  --env POSTGRES_PASSWORD --env POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 postgis/postgis:16-3.5
```

Injecter le mot de passe d'amorçage uniquement dans le processus Docker, puis le remplacer dans PostgreSQL par une valeur temporaire différente. Vérifier le port, le montage et l'identifiant système du nouveau cluster avec le compte `postgres`. Créer `fleet_audit_upgrade` et `fleet_audit_empty` avec `OWNER fleet_owner TEMPLATE template0`, appliquer le provisionnement ci-dessus dans chaque base et installer PostGIS. Pour les tests exigeant des identités réelles, préparer un fichier `PGPASSFILE` temporaire protégé limité à ces bases sur le port 55434 et aux rôles `postgres`, `fleet_migrator`, `fleet_api` et `fleet_audit_maintenance`.

```sql
SELECT current_database(), session_user, current_setting('server_version'),
       inet_server_port(), system_identifier FROM pg_catalog.pg_control_system();
CREATE DATABASE fleet_audit_upgrade OWNER fleet_owner TEMPLATE template0;
CREATE DATABASE fleet_audit_empty OWNER fleet_owner TEMPLATE template0;
REVOKE ALL ON DATABASE fleet_audit_upgrade, fleet_audit_empty FROM PUBLIC;
GRANT CONNECT ON DATABASE fleet_audit_upgrade, fleet_audit_empty
    TO fleet_migrator, fleet_api, fleet_audit_maintenance;
\connect fleet_audit_upgrade
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO fleet_api, fleet_audit_executor;
CREATE EXTENSION IF NOT EXISTS postgis;
\connect fleet_audit_empty
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO fleet_api, fleet_audit_executor;
CREATE EXTENSION IF NOT EXISTS postgis;
```

Depuis `backend/`, dans un processus dédié avec ce fichier explicitement sélectionné et `AUDIT_QA_CLUSTER_ID` réglé sur l'identifiant vérifié du nouveau cluster, exécuter `python -B -m scripts.check_audit_security` avec le Python isolé issu du verrou. Le script vérifie les deux bases par lecture seule avec `postgres` et les identités de connexion avant les migrations. Il applique Alembic depuis le schéma vide et depuis `ad64a918b352` avec des données témoins, exécute `alembic check`, essaie les droits autorisés et interdits et vérifie la purge atomique et concurrente. Il crée et supprime des données de test dans ces deux bases jetables et conserve l'état obtenu pour examen. Après la recette, arrêter uniquement ce conteneur et conserver le volume. Les tests habituels restent sur `fleet_test` derrière leur garde-fou.
