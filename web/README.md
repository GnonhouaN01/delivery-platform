# Baby Delivery — espace web

Application React et TypeScript pour les administrateurs, les gestionnaires et les chauffeurs. Le personnel peut créer un client et ses adresses, préparer une livraison, l'affecter et suivre son statut. Le chauffeur accède à ses missions et aux actions permises par leur statut. Le mode Démonstration simule le parcours de gestion en mémoire, avec un jeu de données neuf à chaque session.

## Démarrer en local

Vite 7 demande Node.js 20.19+ ou 22.12+. La recette utilise Node.js 24 et npm 11. Ouvrir un terminal dans `web/`, puis exécuter les commandes suivantes.

```sh
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Ouvrir `http://127.0.0.1:5173/`. Choisir **Explorer la démonstration** pour naviguer sans service FastAPI.

## Connexion à FastAPI

Pour utiliser des données réelles, sélectionner un environnement préparé et autorisé, avec une base migrée et un compte administrateur ou gestionnaire. Une fois sa configuration chargée, lancer la commande suivante depuis `backend/`. La procédure de préparation est détaillée dans le [guide du backend](../backend/README.md).

```sh
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Copier `.env.example` vers `.env.local` si la configuration locale doit être adaptée. `VITE_API_BASE_URL` définit le préfixe des requêtes. La valeur par défaut `/api/v1` utilise le proxy Vite en local vers `API_PROXY_TARGET`, qui vaut `http://127.0.0.1:8000` par défaut. Redémarrer Vite après un changement. En production, servir l'application avec un repli vers `index.html` pour les routes web et acheminer `/api/v1` vers FastAPI sur la même origine. Une URL API d'origine différente nécessite une configuration CORS compatible côté serveur. Les variables `VITE_*` sont publiques.

| Route | Usage |
|---|---|
| `POST /api/v1/auth/login` | Formulaire OAuth2 avec `username` et `password` |
| `GET /api/v1/auth/me` | Profil et rôle, avec jeton Bearer |
| `POST /api/v1/auth/refresh` | Rotation à partir du `refresh_token` |
| `POST /api/v1/auth/logout` | Révocation du refresh token |
| `GET /api/v1/dashboard/summary` | Totaux, missions par statut, retards et volumes par tranche de dates souhaitées |
| `GET /api/v1/deliveries` | Liste récente et liste recherchée, filtrée et paginée |
| `GET /api/v1/deliveries/{id}` | Détail, client, adresses et affectation |
| `GET, POST /api/v1/customers` et `GET /api/v1/customers/{id}` | Liste, création et fiche client |
| `GET, POST /api/v1/addresses` | Adresses générales ou rattachées à un client |
| `GET /api/v1/drivers` et `GET /api/v1/vehicles` | Ressources actives et affectables |
| `POST /api/v1/deliveries` | Création avec deux adresses distinctes et une date convertie depuis le fuseau du navigateur |
| `PATCH /api/v1/deliveries/{id}` | Modification lorsque la livraison est en attente ou affectée |
| `GET /api/v1/deliveries/{id}/history` et `/proofs` | Historique des statuts et liste des preuves |
| `GET /api/v1/deliveries/{id}/proofs/{proof_id}/file` | Aperçu et téléchargement privés par le personnel |
| `POST /api/v1/deliveries/{id}/assign`, `/unassign`, `/cancel` | Actions du personnel selon le statut, avec contrôle final côté serveur |
| `GET /api/v1/missions` et `/missions/{id}` | Consultation des missions personnelles par un chauffeur |
| `POST /api/v1/missions/{id}/start`, `/fail`, `/complete` | Démarrage et clôture par le chauffeur |
| `GET, POST /api/v1/missions/{id}/proofs` | Liste des preuves de sa mission et enregistrement du nom du réceptionnaire |
| `GET /api/v1/missions/{id}/proofs/{proof_id}/file` | Aperçu et téléchargement privés par le chauffeur de la mission |
| `POST /api/v1/missions/{id}/proofs/upload` | Ajout multipart d'une photo PNG/JPEG ou d'une signature PNG sur une mission en cours |

Les aperçus sont demandés à l'ouverture, avec l'authentification de l'onglet. Les images restent en mémoire pendant l'affichage. Une fermeture d'aperçu, un changement d'écran ou une perte de session libère leur URL locale. Le téléchargement est une action explicite. Le fichier de signature est fourni par le chauffeur au format PNG. Les limites de taille, de dimensions et de nombre de fichiers sont contrôlées par FastAPI.

## Supervision

| Écran | Accès | Routes sous `/api/v1` |
|---|---|---|
| Suivi en direct | Administrateur, gestionnaire | `GET /fleet/locations?include_stale=true`, `GET /deliveries?status=EN_COURS`, `POST /ws/ticket`, WebSocket `/ws/fleet?ticket=…` |
| Notifications | Tous les rôles authentifiés pour leurs propres notifications | `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` |
| Rapports | Administrateur, gestionnaire | `GET /dashboard/summary`, `GET /reports/deliveries`, `GET /reports/deliveries/export` |
| Journal d’audit | Administrateur | `GET /audit-logs` |

Le suivi affiche la dernière position d'une mission en cours. Une mission peut rester sans position. L'état « Position ancienne » utilise le seuil transmis par le serveur et évolue même quand aucun nouvel événement GPS n'arrive. Lors d'une coupure, le navigateur redemande un ticket de connexion avec un délai progressif et rafraîchit aussi les positions par HTTP. Il utilise un seul WebSocket pour les mises à jour de la flotte et les notifications du personnel. Le chauffeur reçoit ses notifications par HTTP, avec un rafraîchissement toutes les 30 secondes dans un onglet visible. En production, le proxy doit transmettre l'upgrade WebSocket et FastAPI doit autoriser l'origine frontend si sa liste d'origines est activée. Éviter de journaliser la chaîne de requête de l'upgrade, qui contient le ticket temporaire à usage unique.

La carte [Leaflet](https://leafletjs.com/reference-1.9.4.html) permet de zoomer, de se déplacer et de centrer une mission ou l'ensemble des positions. Renseigner `VITE_FLEET_TILE_URL` (HTTPS ou chemin de même origine avec `{z}`, `{x}` et `{y}`) et l'attribution requise dans `VITE_FLEET_TILE_ATTRIBUTION`. Si le fournisseur exige un lien, renseigner aussi `VITE_FLEET_TILE_ATTRIBUTION_URL` en HTTPS. Les changements demandent un redémarrage de Vite ou un nouveau build. Une grille et les marqueurs restent visibles en cas de panne des tuiles. L'interface indique la panne et permet de recharger le fond.

Le fournisseur peut déduire la zone affichée à partir des tuiles demandées. Utiliser un service autorisé par l'organisation et appliquer ses conditions d'utilisation, notamment l'attribution et les quotas. Les variables Vite sont intégrées au build. Les clés privées doivent rester en dehors de cette configuration.

La synthèse agrège les statuts selon la date souhaitée, le chauffeur et le véhicule. Les filtres de statut et de retard s'appliquent au tableau et aux exports. Ces derniers téléchargent les fichiers CSV/PDF produits par FastAPI, avec le séparateur CSV choisi dans l'interface. Le journal affiche l'identifiant d'auteur, la cible et les détails projetés par l'API. Les adresses IP et le JSON brut ne sont pas affichés.

Le mode Démonstration utilise des notifications, rapports et événements d'audit fictifs en mémoire. Il ne crée aucune position GPS, ne demande aucun ticket WebSocket et ne produit aucun fichier d'export.

### Proxy inverse et WebSocket

L'exemple [Nginx](nginx.example.conf) sert le build React avec un repli vers `index.html`. Il transmet l'API et l'upgrade de `/api/v1/ws/fleet` à FastAPI, avec TLS côté navigateur. Adapter les chemins, le port, le certificat et la limite de requête multipart à l'installation. Le délai du proxy couvre la cadence actuelle de ping/pong. Conserver la même origine et déclarer l'origine HTTPS dans `WEBSOCKET_ALLOWED_ORIGINS` si la liste d'origines FastAPI est activée. L'URL passe de `http` à `ws` en recette locale et de `https` à `wss` sous TLS. [Configuration WebSocket Nginx](https://nginx.org/en/docs/http/websocket.html)

Chaque reconnexion demande un ticket neuf, y compris après la fermeture d'une connexion devenue trop ancienne. Si le renouvellement de session HTTP échoue, l'application revient à la connexion. Préserver la confidentialité du ticket en supprimant la chaîne de requête des journaux WebSocket. Avec une politique CSP existante, autoriser les images `blob:` pour les aperçus et l'origine approuvée des tuiles. En présence de plusieurs workers FastAPI, la diffusion et la consommation des tickets restent liées au processus selon l'architecture actuelle.

Le graphique utilise les résumés de sept tranches de dates souhaitées. Il ne représente pas des événements d'exécution horodatés. La liste récente suit le tri de création par défaut.

Les jetons vivent en mémoire dans l'onglet. Un rechargement ou un nouvel onglet demande une connexion. Les jetons de renouvellement ne sont ni partagés entre onglets ni persistés. Les réponses 401 concurrentes d'une même session partagent une rotation. Une réponse réseau incertaine pendant cette rotation efface la session locale et demande une nouvelle connexion. Après une déconnexion locale, le navigateur indique si le serveur n'a pas confirmé la révocation.

## Vérifier et construire

```sh
npm test
npm run typecheck
npm run build
npm run preview -- --host 127.0.0.1
```

Les tests API et de navigation utilisent des réponses simulées conformes au contrat FastAPI. La démonstration ne contacte pas FastAPI. Le build de production est généré dans `dist/`.

## Organisation

- `src/api/` contient le transport, les types, les requêtes et les données de démonstration.
- `src/auth/` gère l'état de la session.
- `src/pages/`, `src/layout/` et `src/components/` contiennent les écrans et leur interface commune.
- `src/styles.css` définit les couleurs, les composants et l'adaptation aux écrans étroits.

La maquette Figma n'était pas consultable pendant cette intervention. Les écrans s'appuient sur les couleurs, la typographie Inter et les descriptions fournies.
