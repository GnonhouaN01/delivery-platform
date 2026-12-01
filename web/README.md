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
| `POST /api/v1/deliveries/{id}/assign`, `/unassign`, `/cancel` | Actions du personnel selon le statut, avec contrôle final côté serveur |
| `GET /api/v1/missions` et `/missions/{id}` | Consultation des missions personnelles par un chauffeur |
| `POST /api/v1/missions/{id}/start`, `/fail`, `/complete` | Démarrage et clôture par le chauffeur |
| `GET, POST /api/v1/missions/{id}/proofs` | Liste des preuves et enregistrement du nom du réceptionnaire |

Le suivi en direct, les rapports, les notifications et le journal d'audit restent en préparation. Le formulaire de preuve couvre le nom du réceptionnaire. Les photos, signatures et téléchargements de fichiers ne sont pas exposés dans l'interface de ce lot.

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
