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
