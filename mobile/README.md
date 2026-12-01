# Baby Delivery — application chauffeur Android

L'application utilise Expo SDK 54, React Native 0.81 et TypeScript. React Navigation affiche les missions après vérification du rôle `DRIVER`. Inter, le bleu `#315FF5` et le fond `#F5F7FB` reprennent le design system web.

## Installer et lancer

Installer Node.js, Android Studio, le SDK Android et le NDK demandés par Gradle. Depuis `mobile/`, exécuter les commandes suivantes.

```sh
npm ci
npm run android
```

Redémarrer Metro avec `npm start` après la première installation de l'APK de développement. Le projet Android est généré par Expo. Sur Windows, placer une copie du projet mobile dans un chemin court, par exemple `C:\bdmobile`, si Ninja rencontre la limite de longueur des chemins. Exécuter `npm ci` et le build dans cette copie.

## Configurer FastAPI

Copier `.env.example` en `.env.local`, puis redémarrer Metro après une modification. `EXPO_PUBLIC_API_URL` est incluse dans le bundle et doit contenir uniquement l'URL du service. Les identifiants se saisissent dans l'écran de connexion.

- **Émulateur Android Studio.** Utiliser `http://10.0.2.2:8000/api/v1` avec le build de débogage. Cette adresse atteint le service local sur le poste de développement. Démarrer FastAPI sur un environnement approuvé et vérifier d'abord `/api/v1/health`.
- **Appareil physique.** Utiliser une URL HTTPS accessible depuis le téléphone et un certificat reconnu par Android, par exemple `https://api-recette.example.invalid/api/v1`. Un build de production exige également HTTPS. Configurer l'URL avant le build.
- Utiliser un compte chauffeur actif possédant une livraison affectée dans l'environnement autorisé.

## Parcours et permissions

Depuis **Mes missions**, ouvrir une livraison affectée et la démarrer. Le GPS se demande explicitement dans une mission en cours. L'autorisation Android concerne uniquement l'utilisation au premier plan. Le suivi s'arrête si l'application passe en arrière-plan, quitte la mission ou demande sa clôture. À la reprise, l'application vérifie à nouveau l'état de la mission avant d'écouter le GPS. La cadence tient compte de la valeur renvoyée par FastAPI. Après un incident réseau, le même UUID est réutilisé pour la mesure en attente tant que l'écran et le suivi restent actifs.

Le chauffeur peut saisir le nom du réceptionnaire, prendre une photo ou tracer une signature. La caméra demande son autorisation à l'ouverture. L'aperçu précède l'envoi. Les photos sont en JPEG ou PNG et la signature est exportée en PNG. Les fichiers de preuve sont conservés temporairement dans le cache privé. Ils sont supprimés après envoi, annulation ou sortie de l'écran lorsque le processus reste actif. Android gère le cache après un arrêt forcé. La confirmation d'une livraison exige le nom du réceptionnaire ou une signature selon le contrat actuel. L'échec exige un motif.

Le jeton d'accès reste en mémoire. Le jeton de renouvellement est conservé dans Expo SecureStore et associé à l'adresse de l'API. Il est retiré du stockage avant la demande de rotation. En cas de résultat incertain, la connexion est demandée à nouveau. Les requêtes simultanées partagent la même rotation.

## Routes intégrées

Routes sous `/api/v1`.

| Parcours | Contrat |
|---|---|
| Connexion et session | `POST /auth/login` en formulaire OAuth2, `GET /auth/me`, `POST /auth/refresh`, `POST /auth/logout` |
| Missions | `GET /missions` paginé, `GET /missions/{id}` |
| Transitions | `POST /missions/{id}/start`, `/complete` et `/fail` avec `motif` |
| Preuves | `GET /missions/{id}/proofs`, `POST /missions/{id}/proofs` et `POST /missions/{id}/proofs/upload` en multipart `type` et `file` |
| GPS | `POST /locations` en lot, avec `client_event_id`, coordonnées, précision et `recorded_at` |

## Validation

```sh
npm run typecheck
npm test
npm run config
npx expo install --check
npm run export:android
```

Les tests Node couvrent les parcours du client TypeScript, l'accès conditionnel selon le statut, les erreurs réseau, la rotation, les corps multipart et la cadence GPS. L'export Metro produit un bundle, tandis que `npm run android` compile et lance l'application avec un environnement Android compatible. Un essai sur appareil reste nécessaire pour couvrir les interactions tactiles, la caméra et le GPS du matériel.

Pour la recette Android, vérifier la connexion, l'actualisation de la liste, la demande de localisation et sa suspension en arrière-plan, la capture puis l'envoi d'une photo et d'une signature, la confirmation et l'échec sur deux missions distinctes. Vérifier les changements dans une base autorisée.
