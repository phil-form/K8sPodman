# Exercice — Boutique, saison 4 (configuration, secrets et données persistantes)

Technologie : la même application 3 tiers qu'aux chapitres [3](../../03_PodmanQuotidien/boutique/README.md), [4](../../04_PodsSystemd/boutique/README.md) et [6](../../06_ObjetsFondamentaux/boutique/README.md) : PostgreSQL 17, API Node.js (`cp1:5000/backend:1.0`), frontend nginx (`cp1:5000/boutique-web:1.0`). Les images sont dans le registre du labo : rien à construire. Vous pouvez partir de vos manifestes de la saison 3.

## Fiche technique (rappel et compléments)

| Tier | Image | Écoute sur | Variables |
|---|---|---|---|
| `db` | `docker.io/library/postgres:17-alpine` | 5432 | `POSTGRES_DB`, `POSTGRES_USER`, et `POSTGRES_PASSWORD` **ou** `POSTGRES_PASSWORD_FILE` (chemin d'un fichier contenant le mot de passe) |
| `api` | `cp1:5000/backend:1.0` | 3000 | `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (**obligatoires**, variables uniquement) |
| `web` | `cp1:5000/boutique-web:1.0` | **8080** | `BACKEND_HOST` (défaut `api`), `BACKEND_PORT` (défaut `3000`) |

- Données de la base : `/var/lib/postgresql/data`. Les variables `POSTGRES_*` ne servent qu'à l'**initialisation** d'un dossier vide.
- L'API est **sans état** ; elle **se termine avec le code 0** si la base est injoignable.
- Le frontend (utilisateur non root, UID 101) sert les fichiers de `/usr/share/nginx/html` et relaie `/api/…` vers l'API ; `GET /health` répond `ok` ; `GET /info` indique le pod qui a répondu et le backend utilisé. Les variables `BACKEND_*` sont lues **au démarrage** de nginx.
- Points d'accès de l'API (via `/api/…`) : `GET /items`, `POST /users/register` (`username`, `userpassword`, `useremail`, `userdescription`), `POST /users/login` (renvoie un `token`), `POST /items` (jeton : `Authorization: Bearer <token>`), `GET /basket`, `PUT /basket/add`.

## Contexte

La saison 3 a deux défauts que l'équipe sécurité refuse en production : le mot de passe de la base est **écrit en clair** dans les manifestes (et donc dans Git), et les comptes et articles **disparaissent** dès que le pod de la base est recréé. Le service marketing voudrait aussi publier de courtes **annonces** sur le site, sans passer par l'équipe de développement.

Tout se fait dans le namespace **`boutique7`**, depuis `cp1`. Le frontend sera joignable sur le port **30780** des nœuds.

## Travail demandé

1. Créez le namespace `boutique7`. Créez un Secret **`db-creds`** contenant trois clés, `DB_USER` (`boutique`), `DB_NAME` (`boutique`) et `DB_PASSWORD`, **sans** écrire le mot de passe dans un fichier, et idéalement sans même le choisir vous-même. Affichez le Secret en YAML : le mot de passe est-il protégé ? Qui peut le lire ?
2. Écrivez `config.yaml` : une ConfigMap **`boutique-config`** avec la configuration **non sensible** (`DB_HOST`, `BACKEND_HOST`, `BACKEND_PORT`), et une ConfigMap **`annonce`** avec une clé `index.html` contenant un court message HTML (« Livraison offerte dès 50 € d'achat. »).
3. Écrivez `db.yaml` : la base devient un **StatefulSet** `db` à une réplique, avec un Service **headless** `db` et un **`volumeClaimTemplates`** de 1 Gi (classe `local-path`). Contraintes :
   - `POSTGRES_USER` et `POSTGRES_DB` viennent du Secret `db-creds` ;
   - le mot de passe est transmis par **fichier** (`POSTGRES_PASSWORD_FILE`), jamais par variable ;
   - une sonde `pg_isready` indique quand la base est prête.

   Appliquez-le et observez la PVC **avant** et **après** le démarrage du pod. Sur quel nœud tourne `db-0` ? Où sont ses données, concrètement ?
4. Adaptez `api.yaml` et `web.yaml` : plus **aucune** valeur de configuration écrite en dur, tout vient de `boutique-config` et de `db-creds`. Le frontend sert l'annonce sur **`/annonce/`** sans masquer le reste du site, et son Service `NodePort` utilise le port **30780**. Testez :

   ```bash
   curl -s http://192.168.56.121:30780/info
   curl -s http://192.168.56.121:30780/annonce/
   curl -s http://192.168.56.121:30780/api/items
   ```

   Créez un compte, connectez-vous et ajoutez un article. Le mot de passe de la base apparaît-il dans `kubectl describe pod` d'un pod de l'API ? Et dans le conteneur ?
5. Supprimez le pod `db-0`. Sur quel nœud revient-il ? L'article et le compte sont-ils toujours là ? Comparez avec la saison 3.
6. Supprimez le **StatefulSet** `db`. Que deviennent le pod et la PVC ? Que renvoie `/api/items` ? Que deviennent les pods de l'API (consultez leurs journaux) ? Réappliquez `db.yaml` : les données sont-elles revenues ? La boutique se rétablit-elle seule ?
7. Le marketing change l'annonce : « Soldes : -20 % sur toute la boutique ! ». Modifiez la ConfigMap `annonce` (sans toucher aux Deployments) et mesurez le temps avant que `/annonce/` affiche le nouveau message. Interrogez-le plusieurs fois de suite : tous les pods affichent-ils la même chose au même moment ?
8. Une erreur de configuration passe en production : `BACKEND_PORT` vaut `3001` dans `boutique-config`. La boutique tombe-t-elle tout de suite ? Après combien de temps ? Que se passe-t-il au prochain `kubectl rollout restart deploy/web` ? Que montre `/info` ? Corrigez.

Bonus :

- **Rotation du mot de passe** : changez le mot de passe de la base, sans perdre de données ni (presque) d'interruption. Dans quel ordre faut-il agir ? Que se passe-t-il si on modifie seulement le Secret, puis qu'on redémarre l'API ? Pourquoi les **anciens** pods de l'API ont-ils tous disparu alors que les nouveaux ne fonctionnent pas ?
- L'API ne lit que des variables. Faites-lui tout de même lire le mot de passe depuis un **fichier** monté, pour qu'il n'apparaisse pas dans `printenv` du conteneur (indice : chapitre 3).
- Que se passerait-il en supprimant le namespace `boutique7` ? Comment protéger les données de la base contre cette erreur ?
- Pourquoi un Service *headless* pour la base ? Que résout `db-0.db` ? Pourquoi ne faut-il **pas** passer le StatefulSet `db` à 2 répliques ?

> Images utiles : `docker.io/library/postgres:17-alpine`, `cp1:5000/backend:1.0`, `cp1:5000/boutique-web:1.0`. Outil utile : `openssl rand -base64 18` (mot de passe aléatoire).
