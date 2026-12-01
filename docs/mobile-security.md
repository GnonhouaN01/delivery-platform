# Dépendances mobiles — contrôle du 2 décembre 2026

`npm audit` signalait huit **entrées par paquet**, dont certaines propageaient le même avis le long de l’arbre Expo. Le projet utilise Expo 54.0.38, React Native 0.81.5 et Metro 0.83.3. Après correction, l’audit recense six entrées, cinq modérées et une élevée.

## Correctif appliqué

`expo@54.0.38 → @expo/metro-config@54.0.17 → postcss` résolvait PostCSS 8.4.49. Les avis couvrent le traitement du CSS et de ses cartes de source dans la chaîne de compilation. Le dernier avis touche les versions jusqu’à 8.5.22. Le manifeste impose **8.5.23** uniquement sous `@expo/metro-config`, sans changement d’Expo, de React Native ou de version majeure PostCSS. [Avis sur les cartes de source](https://github.com/advisories/GHSA-fxqj-rqcc-2cmp) · [Avis sur le rendu CSS](https://github.com/advisories/GHSA-qx2v-qp2m-jg93)

Cette version dépasse la plage `~8.4.32` déclarée par Expo Metro. Le risque de régression porte sur le traitement CSS et les cartes de source. Le projet Android utilise les styles React Native. Le traitement d’un CSS local, la compatibilité des modules Expo, le typage, les tests et l’export Metro permettent de vérifier la résolution effective du correctif.

## Avis résiduels

| Entrée npm | Version et dépendance | Impact sur Baby Delivery |
| --- | --- | --- |
| `image-size` · élevée | 1.2.1, via `expo → @expo/metro → metro@0.83.3`. Les deux avis ICNS et JXL/HEIF sont corrigés en 2.0.3. | Metro utilise ce module pour les ressources qu’il reçoit au build. Les photos et signatures envoyées par le chauffeur sont validées par FastAPI/Pillow et suivent un flux distinct. Le risque subsiste pour des ressources non approuvées entrant dans la compilation. |
| `glob` · modérée | 13.0.7, via Expo CLI, la configuration Expo et le calcul d’empreinte. L’avis direct couvre 13.0.5 à 14.0.5. | Le chemin concerné traite les motifs de recherche de fichiers de l’outillage. Les formulaires et les routes chauffeur ne fournissent pas ces motifs. |
| `minimatch` · modérée | 9.0.9 sous Expo CLI et 10.2.6 via Glob et Expo Fingerprint. Les avis recensés couvrent ces versions. | Le paquet est utilisé pour les motifs de fichiers lors de la configuration et de la compilation. |
| `@expo/cli`, `@expo/fingerprint`, `expo` · modérées | 54.0.28, 0.15.5 et 54.0.38. Entrées propagées depuis les dépendances de l’outillage. | Elles signalent la même exposition de la chaîne Expo sur le poste qui traite le projet. |

Les versions correctives indiquées pour `image-size`, `glob` et `minimatch` exigent une montée majeure par rapport aux versions verrouillées. La suggestion automatique de npm migre Expo vers 58.1.0. Ces migrations restent à qualifier séparément. [Avis image-size ICNS](https://github.com/advisories/GHSA-w3rx-r6r6-pgpr) · [Avis image-size JXL et HEIF](https://github.com/advisories/GHSA-5p2g-fcmc-qvqq) · [Avis Glob](https://github.com/advisories/GHSA-qxr8-q827-836c) · [Avis Minimatch](https://github.com/advisories/GHSA-c859-jr93-m5j4)
