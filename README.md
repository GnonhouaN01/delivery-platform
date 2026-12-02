# Baby Delivery

[![Backend CI](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/backend-ci.yml/badge.svg?branch=main)](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/backend-ci.yml)
[![Web CI](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/web-ci.yml)
[![Mobile CI](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/mobile-ci.yml/badge.svg?branch=main)](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/mobile-ci.yml)
[![Sécurité des dépendances](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/GnonhouaN01/delivery-platform/actions/workflows/security.yml)

Baby Delivery centralise la planification, l’affectation, l’exécution et le suivi des livraisons. Le personnel organise les opérations depuis le web. Les chauffeurs exécutent leurs missions depuis Android. Les deux interfaces utilisent la même API FastAPI, versionnée sous `/api/v1`.

## Fonctionnalités

- Clients et adresses, chauffeurs et véhicules, création et affectation des livraisons.
- Parcours chauffeur avec changement de statut, confirmation de livraison ou déclaration d’échec avec motif.
- Preuves privées avec nom du réceptionnaire, photo et signature, consultables selon les droits.
- Suivi GPS au premier plan pendant une mission en cours et suivi web de la flotte par WebSocket.
- Tableau de bord, notifications internes, rapports, exports CSV/PDF et journal d’audit réservé aux administrateurs.

## Aperçu des applications

Captures prises dans les applications avec des données fictives. La position et la scène de la caméra Android proviennent de l’émulateur.

### Web — espace de gestion

| Connexion | Tableau de bord |
| --- | --- |
| ![Écran de connexion web](docs/screenshots/web-connexion.webp) | ![Tableau de bord des livraisons](docs/screenshots/web-tableau-de-bord.webp) |

| Livraisons | Détail et preuves |
| --- | --- |
| ![Liste et filtres des livraisons](docs/screenshots/web-livraisons.webp) | ![Détail d’une livraison et preuves](docs/screenshots/web-detail.webp) |

| Suivi GPS | Rapports |
| --- | --- |
| ![Suivi GPS d’une mission](docs/screenshots/web-suivi.webp) | ![Rapports de livraison et exports](docs/screenshots/web-rapports.webp) |

### Android — espace chauffeur

| Connexion | Mes missions | Mission active | Preuve de livraison |
| --- | --- | --- | --- |
| ![Connexion chauffeur](docs/screenshots/android-connexion.webp) | ![Liste des missions du chauffeur](docs/screenshots/android-missions.webp) | ![Trajet et suivi d’une mission active](docs/screenshots/android-mission-active.webp) | ![Aperçu d’une preuve de livraison](docs/screenshots/android-preuve.webp) |

## Monorepo

| Dossier | Rôle | Technologies |
| --- | --- | --- |
| [`backend/`](backend/README.md) | API, règles métier, migrations et tests | Python 3.14, uv, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16 et PostGIS |
| [`web/`](web/README.md) | Espace de gestion | React, TypeScript, Vite, Leaflet |
| [`mobile/`](mobile/README.md) | Application chauffeur Android | Expo SDK 54, React Native, TypeScript, React Navigation |
| [`docs/`](docs/PROGRESS.md) | Référentiels, suivi et exploitation | Markdown et PDF |

## Démarrage local

Installer **Python 3.14**, **uv**, **Node.js 22.12+ ou 24** et **npm**. Préparer PostgreSQL 16 avec PostGIS. Pour Android, installer Android Studio, le SDK Android, le NDK et le JDK demandés par Gradle.

### Backend

Depuis `backend/`, préparer l’environnement et la configuration à partir de [`.env.example`](backend/.env.example). Le provisionnement des rôles et des privilèges du journal d’audit précède la migration. Suivre le [guide PostgreSQL et Alembic](backend/README.md#rôles-postgresql-et-migration-du-journal), qui distingue le compte de migration du rôle d’exécution et documente le garde-fou de test.

```sh
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked alembic check
```

Exécuter Alembic avec l’identité de migration. Une fois les droits d’exécution accordés, utiliser la configuration API pour le serveur local. Le [script de création d’administrateur](backend/scripts/create_admin.py) permet d’initialiser un compte sur l’environnement autorisé.

```sh
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La documentation interactive est accessible localement à `http://127.0.0.1:8000/docs`. La santé de l’API est exposée sous `/api/v1/health`.

### Web

Depuis `web/` :

```sh
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Ouvrir `http://127.0.0.1:5173/`. Vite transmet l’API et le WebSocket à FastAPI. L’écran de connexion propose aussi une démonstration web autonome.

### Android

Depuis `mobile/` :

```sh
npm ci
npm run android
```

L’émulateur Android Studio utilise `http://10.0.2.2:8000/api/v1` en développement. Configurer une URL HTTPS accessible depuis le téléphone pour un appareil physique. Le [guide mobile](mobile/README.md) décrit les permissions ainsi que le chemin court à utiliser si Ninja atteint la limite Windows.

## Configuration

| Application | Variables principales |
| --- | --- |
| [Backend](backend/.env.example) | `ENVIRONMENT`, `DATABASE_URL`, `SECRET_KEY`, `WEBSOCKET_ALLOWED_ORIGINS` et `STORAGE_DIR`. Les valeurs et les chemins privés sont injectés localement. |
| [Web](web/.env.example) | `VITE_API_BASE_URL` et `API_PROXY_TARGET`. Le fond cartographique est optionnel et sa configuration comprend l’attribution du fournisseur. |
| [Android](mobile/.env.example) | `EXPO_PUBLIC_API_URL`. Cette valeur est intégrée au bundle. |

Les variables `VITE_*` et `EXPO_PUBLIC_*` sont publiques. Les secrets et les identifiants PostgreSQL se configurent côté serveur.

## Tests et sécurité

| Composant | Commandes depuis le dossier correspondant |
| --- | --- |
| Backend | `uv run --locked pytest -q -ra --tb=short -p no:cacheprovider tests`, après [configuration du garde-fou PostgreSQL](backend/README.md#lancer-pytest) |
| Web | `npm test`, `npm run typecheck`, `npm run build` |
| Android | `npm test`, `npm run typecheck`, `npm run config`, `npx expo install --check`, `npm run export:android` |

Les droits sont vérifiés par l’API. Les chauffeurs accèdent à leurs missions et déclenchent le GPS au premier plan. Les preuves sont servies par des routes privées. Le journal d’audit utilise des rôles PostgreSQL séparés. **`fleet_test` est réservé à la recette** et les fixtures peuvent y reconstruire les tables.

## Intégration continue

GitHub Actions exécute les quatre workflows sur chaque pull request. Sur un push vers `main`, chaque workflow est déclenché par les modifications qui le concernent. La CI utilise Python 3.14 et uv 0.12.8 pour le backend, et Node.js 24 pour le web et Android.

| Workflow | Commandes équivalentes en local |
| --- | --- |
| [Backend](.github/workflows/backend-ci.yml) | Depuis `backend/`, `uv sync --locked`, puis `uv run --locked alembic upgrade head` et `uv run --locked alembic check` sur une [base de migrations dédiée](backend/README.md#bases-et-environnements). Exécuter ensuite `uv run --locked pytest -q -ra --tb=short -p no:cacheprovider tests` sur [`fleet_test` avec le garde-fou](backend/README.md#lancer-pytest). La CI crée ces deux bases dans un service PostGIS éphémère. |
| [Web](.github/workflows/web-ci.yml) | Depuis `web/`, `npm ci --no-audit`, `npm test`, `npm run typecheck` et `npm run build`. |
| [Mobile](.github/workflows/mobile-ci.yml) | Depuis `mobile/`, `npm ci --no-audit`, `npm test`, `npm run typecheck`, `npm run config`, `npx --no-install expo install --check` et `npm run export:android` avec une `EXPO_PUBLIC_API_URL` HTTPS. |
| [Sécurité](.github/workflows/security.yml) | Depuis `web/` puis `mobile/`, `npm ci --ignore-scripts --no-audit` et `node ../.github/scripts/npm-audit.mjs`. L’audit compare l’arbre complet à l’arbre sans dépendances de développement. |

Les avis npm figurent dans le résumé de chaque exécution. Ils sont informatifs, toutes sévérités confondues. Une erreur de registre ou un rapport invalide fait échouer le job. Avec Expo, l’arbre npm de production peut encore contenir de l’outillage de compilation. L’export Android valide le bundle Metro et Hermes. La compilation et la signature d’un APK, les essais sur appareil et la mise en service se vérifient séparément selon la [checklist de déploiement](docs/DEPLOYMENT.md).

## État et limites

Le backend, le web et Android ont été intégrés dans un environnement local de recette. Les résultats détaillés et les limites de sécurité des dépendances sont disponibles dans le [suivi du projet](docs/PROGRESS.md) et le [bilan des dépendances mobiles](docs/mobile-security.md). La distribution Android signée, le téléphone physique et la configuration du site cible font partie de la [checklist de déploiement](docs/DEPLOYMENT.md).

[Maquettes Figma Baby Delivery](https://www.figma.com/design/dIVd4fX9TsZPWWVYji3Efd)
