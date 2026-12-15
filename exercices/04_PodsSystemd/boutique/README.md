# Exercice — Boutique, saison 2 (pod, YAML Kubernetes, Quadlet)

Technologie : la même application 3 tiers qu'au [chapitre 3](../../03_PodmanQuotidien/boutique/README.md) : PostgreSQL 17, API Node.js (`cp1:5000/backend:1.0`), frontend nginx (`cp1:5000/boutique-web:1.0`). Les trois images sont **prêtes** : rien à construire.

> Si vous n'avez pas publié `cp1:5000/boutique-web:1.0` au chapitre 3, une image équivalente est déjà dans le registre du labo.

## Fiche technique (rappel)

| Conteneur | Image | Écoute sur | Variables |
|---|---|---|---|
| `db` | `docker.io/library/postgres:17-alpine` | 5432 | `POSTGRES_DB=boutique`, `POSTGRES_USER=boutique`, `POSTGRES_PASSWORD` (ou `POSTGRES_PASSWORD_FILE`) |
| `api` | `cp1:5000/backend:1.0` | 3000 | `DB_HOST`, `DB_NAME=boutique`, `DB_USER=boutique`, `DB_PASSWORD` (variable uniquement) |
| `web` | `cp1:5000/boutique-web:1.0` | **8080** | `BACKEND_HOST` (défaut `api`), `BACKEND_PORT` (défaut `3000`) |

- Données de la base : `/var/lib/postgresql/data`. Santé de la base : `pg_isready -U boutique -d boutique`.
- Santé du frontend : `GET /health` (port 8080). Diagnostic : `GET /info`.
- L'API **se termine** si la base est injoignable à son démarrage.
- Points d'accès de l'API, relayés par le frontend sous `/api/…` : `GET /items`, `POST /users/register`, `POST /users/login`, `POST /items` (jeton), `GET /basket` (jeton), `PUT /basket/add` (jeton).

## Contexte

La recette du chapitre 3 a plu, mais elle tient en une dizaine de commandes que personne ne veut retaper, et elle ne survit pas à un redémarrage du serveur. L'équipe vous demande :

- de **regrouper** la pile pour qu'elle se manipule d'un bloc ;
- d'en produire une **description YAML Kubernetes**, qui servira de base au futur déploiement sur le cluster ;
- de l'installer sur **`node1`** comme un **service** : démarrage au boot, sans session ouverte, et mise à jour automatique du frontend quand l'équipe publie une nouvelle version sous l'étiquette **`prod`**.

Tout se fait sur `node1`, en rootless, avec le compte `vagrant`. Le frontend doit être joignable sur le port **8080** de `node1`.

## Travail demandé

1. **Un pod.** Créez un secret `boutique-db-mdp` et un volume `boutique-db`, puis un pod `boutique` qui contient les trois conteneurs (`db`, `api`, `web`). Quelles valeurs donnez-vous à `DB_HOST` et `BACKEND_HOST` ? Où publiez-vous le port 8080 ? Vérifiez :

   ```bash
   curl -s http://node1:8080/info
   curl -s http://node1:8080/api/items
   ```

   Créez un compte, connectez-vous et ajoutez un article (navigateur `http://192.168.56.122:8080` ou `curl`).
2. Dans quel ordre avez-vous lancé les conteneurs ? Que se passerait-il si `api` démarrait avant que la base soit prête ?
3. **Vers Kubernetes.** Générez le manifeste du pod (`podman kube generate`) dans `~/boutique/boutique-genere.yaml`. Relisez-le attentivement : qu'est-ce qui **manque** ou qui est **faux** par rapport à ce que vous avez lancé ? (mot de passe, contrôles de santé, ports…)
4. Écrivez un manifeste corrigé `~/boutique/boutique.yaml` : un objet `Secret`, un `PersistentVolumeClaim` nommé `boutique-db`, et le pod, avec le mot de passe lu dans le Secret (`secretKeyRef`), une sonde pour la base et une pour le frontend, et le port 8080 sur le bon conteneur.
5. Supprimez le pod (pas le volume), puis jouez votre manifeste avec `podman kube play`. L'article créé à l'étape 1 est-il toujours là ? Pourquoi ? Que se passerait-il si vous changiez le mot de passe dans le Secret ?
6. **Un service.** Défaites le pod (`podman kube down`) et installez le manifeste comme service **Quadlet** `boutique.service`, qui démarre automatiquement. Redémarrez `node1` (`sudo reboot`) et, sans rien lancer à la main, vérifiez que la boutique répond et que l'article est toujours là. Qu'est-ce qui permet ce démarrage sans session ouverte ?
7. **Mise à jour automatique.** Publiez l'image du frontend sous l'étiquette `cp1:5000/boutique-web:prod`, et faites en sorte que le **seul** conteneur `web` soit mis à jour automatiquement quand cette étiquette change. Simulez une nouvelle version (par exemple la même image reconstruite avec une version `1.1.0` dans `/info`), publiez-la sous `prod` et déclenchez la mise à jour. Que devient le reste du pod ? Les données ?

Bonus :

- Planifiez la mise à jour automatique toutes les nuits.
- Au lieu d'un `.kube`, décrivez la pile avec des fichiers Quadlet `.network`, `.volume` et trois `.container` (un service par tier). Avantages et inconvénients par rapport au pod ?
- Le mot de passe est en clair dans `boutique.yaml`. Comment l'éviter avec Podman ? (indice : `podman kube play` sait utiliser un secret Podman existant portant le nom du Secret)
- Pourquoi, dans Kubernetes, ne mettra-t-on **pas** les trois conteneurs dans le même pod ?

> Images utiles : `docker.io/library/postgres:17-alpine`, `cp1:5000/backend:1.0`, `cp1:5000/boutique-web:1.0`.
