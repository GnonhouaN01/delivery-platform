# Baby Delivery — checklist de déploiement

Cette checklist prépare une installation contrôlée. Consigner le responsable, la cible et les preuves de chaque contrôle avant la mise en service.

## Serveurs et réseau

- [ ] Configurer le DNS, le certificat et son renouvellement. Ouvrir l’API et le web en HTTPS, le suivi en WSS, puis vérifier les routes et le WebSocket depuis les clients cibles.
- [ ] Adapter le [proxy Nginx](../web/nginx.example.conf). Servir la SPA, transmettre l’upgrade WebSocket et configurer les délais et les limites d’upload. Restreindre l’accès direct à FastAPI. Valider les origines et la liste des proxys autorisés à fournir des en-têtes transférés. Exclure les tickets WebSocket des journaux.
- [ ] Réserver un seul processus pour les connexions temps réel et les tickets tant que le projet utilise l’état en mémoire. Vérifier la reconnexion, la rotation des tickets et la charge prévue.
- [ ] Injecter les secrets par le coffre d’exploitation. Séparer les variables API, migration, maintenance et recette. Contrôler les droits des clés, leur rotation et le périmètre des variables publiques.

## Base, fichiers et exploitation

- [ ] Préparer PostgreSQL/PostGIS selon le [guide backend](../backend/README.md#rôles-postgresql-et-migration-du-journal). Appliquer les révisions sur une cible identifiée avec le rôle de migration, vérifier la tête Alembic et revenir au rôle API restreint.
- [ ] Sauvegarder la base et les preuves de manière coordonnée. Chiffrer les copies, définir leur rétention et exercer une restauration avec contrôle d’intégrité et application des purges.
- [ ] Placer les preuves dans un volume privé persistant. Restreindre les permissions, surveiller la capacité et vérifier les réponses aux accès refusés. Le proxy doit préserver les protections de cache des fichiers.
- [ ] Choisir un fournisseur de tuiles autorisé, vérifier attribution, quotas, confidentialité de la zone affichée et comportement de secours. Documenter la configuration dans le [guide web](../web/README.md).
- [ ] Mettre en place les logs applicatifs, la supervision et les alertes. Séparer le journal d’audit, planifier et surveiller les purges prévues. Exclure des logs les jetons, les mots de passe et les données sensibles. Valider la durée des sauvegardes séparément de celle de la base active.

## Android et recette finale

- [ ] Vérifier depuis un appareil physique ARM64 l’URL HTTPS et les permissions caméra et GPS au premier plan. Tester le refus de permission, la fermeture de session et l’arrêt du suivi.
- [ ] Choisir la version et le code de version de distribution. Générer ou reprendre une clé de signature dans le coffre approuvé, configurer Gradle ou EAS pour signer un **build de distribution**, puis vérifier la signature et la mise à niveau sur appareil. Construire un APK pour un canal interne ou un AAB pour un futur canal Play selon les exigences du canal. Un APK de débogage signé par la clé de développement sert à la recette. [Guide Android de signature](https://developer.android.com/studio/publish/app-signing)
- [ ] Rejouer la recette avec deux missions témoins, dont une en échec. Valider HTTPS, WSS, notifications, exports, audit, traces et restauration. Traiter les avis résiduels recensés dans le [bilan de sécurité](mobile-security.md).
