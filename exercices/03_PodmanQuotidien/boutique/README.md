# Exercice — Boutique (PostgreSQL + Node.js + nginx)

Technologie : application **3 tiers**, livrée en deux morceaux par l'équipe de développement :

- **`api`** : API REST en Node.js 22 (Express + TypeORM), **déjà construite** et publiée dans le registre de l'entreprise : `cp1:5000/backend:1.0` ;
- **`web`** : frontend statique (HTML + JavaScript) servi par **nginx**, qui relaie aussi les appels `/api/…` vers l'API. Sources dans `web/` : l'image est **à construire**.

La base de données est un **PostgreSQL 17** standard.

```
 navigateur ──▶ web (nginx, 8080) ──/api/──▶ api (Node.js, 3000) ──▶ db (PostgreSQL, 5432)
```

## Fiche technique — `db` (PostgreSQL)

Image : `docker.io/library/postgres:17-alpine`

| Paramètre | Valeur |
|---|---|
| Base | `boutique` |
| Utilisateur | `boutique` |
| Mot de passe | au choix, **jamais en clair** dans une commande ou un fichier versionné |
| Données | `/var/lib/postgresql/data` |
| Santé | `pg_isready -U boutique -d boutique` |

> L'image accepte `POSTGRES_PASSWORD` (valeur) ou `POSTGRES_PASSWORD_FILE` (chemin d'un fichier contenant le mot de passe).

## Fiche technique — `api` (Node.js)

Image : `cp1:5000/backend:1.0` — Port : **3000** — Utilisateur : root (image non durcie)

| Variable | Rôle | Valeur |
|---|---|---|
| `DB_HOST` | Nom d'hôte de PostgreSQL (**obligatoire**) | — |
| `DB_NAME` | Base (**obligatoire**) | `boutique` |
| `DB_USER` | Utilisateur (**obligatoire**) | `boutique` |
| `DB_PASSWORD` | Mot de passe (**obligatoire**, variable uniquement : pas de variante `_FILE`) | — |

- Port de PostgreSQL fixé à 5432. Tables créées automatiquement au démarrage.
- Si la base est injoignable au démarrage, l'erreur est affichée et le processus **se termine** (code 0).

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/items` | Liste des articles |
| POST | `/users/register` | Créer un compte (`username`, `userpassword`, `useremail`, `userdescription`) |
| POST | `/users/login` | Connexion (`username`, `userpassword`) : renvoie un jeton JWT |
| POST | `/items` | Ajouter un article (jeton requis) |
| GET | `/basket` | Panier (jeton requis) |
| PUT | `/basket/add` | Ajouter au panier (`id`, `quantity`, jeton requis) |

## Fiche technique — `web` (nginx)

Sources : `web/` — Image de base imposée : `docker.io/nginxinc/nginx-unprivileged:1.28-alpine` (utilisateur `nginx`, UID 101)

Port : **8080**

| Fichier | Destination dans l'image |
|---|---|
| `index.html`, `app.js`, `style.css` | `/usr/share/nginx/html/` |
| `default.conf.template` | `/etc/nginx/templates/` : au démarrage, l'image remplace `${BACKEND_HOST}` et `${BACKEND_PORT}` par les variables d'environnement, et écrit `/etc/nginx/conf.d/default.conf` |

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `BACKEND_HOST` | Nom d'hôte de l'API | `api` |
| `BACKEND_PORT` | Port de l'API | `3000` |

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/` | Application (navigateur) |
| GET | `/api/…` | Relayé vers l'API (préfixe `/api` retiré) |
| GET | `/health` | Santé du frontend (`ok`) |
| GET | `/info` | Version, conteneur, client, backend utilisé (JSON) |

## Contexte

L'équipe veut une plateforme de recette de la boutique sur `cp1`, sans Docker et sans droits root : tout doit tourner avec **Podman rootless** sous le compte `vagrant`. Le frontend doit être joignable depuis le réseau sur le port **8080** ; la base et l'API ne doivent **pas** être exposées. Les données doivent survivre à la recréation des conteneurs.

## Travail demandé

1. Sans télécharger l'image, déterminez avec **Skopeo** ce que contient `cp1:5000/backend:1.0` : port exposé, commande de démarrage, utilisateur, taille approximative (nombre de couches). Quelles étiquettes existent dans le dépôt `cp1:5000/backend` ?
2. Écrivez le `Containerfile` du frontend (variables par défaut comprises) avec un **contrôle de santé** sur `/health`. Construisez `boutique-web:1.0` et vérifiez que le contrôle de santé figure bien dans l'image. Publiez l'image sous `cp1:5000/boutique-web:1.0`.
3. Préparez les ressources : un **réseau** `boutique`, un **volume** `boutique-db`, un **secret** `boutique-db-mdp` contenant le mot de passe de la base. Le mot de passe ne doit apparaître ni dans l'historique du shell ni dans `podman inspect`.
4. Lancez `db` : volume, secret consommé **en fichier**, contrôle de santé. Attendez qu'elle soit `healthy`.
5. Lancez `api` sur le réseau, avec le secret consommé **en variable**. Lancez `web`, publié sur le port 8080. Testez depuis `node1` :

   ```bash
   curl -s http://cp1:8080/health
   curl -s http://cp1:8080/info
   curl -s http://cp1:8080/api/items
   ```

   Créez un compte, connectez-vous, ajoutez un article et mettez-le dans votre panier (dans le navigateur sur `http://192.168.56.121:8080`, ou avec `curl`).
6. Quelle adresse de client `/info` affiche-t-il pour une requête venue de `node1` ? Pourquoi n'est-ce pas `192.168.56.122` (chapitre 2) ?
7. Supprimez et recréez `api`. L'article est-il toujours là ? Interrogez `/api/items` à travers `web` : que se passe-t-il ? Pourquoi ? Corrigez.
8. Lancez une seconde `api` **sur le réseau par défaut** (sans `--network`). Que devient-elle ? Pourquoi ?

Bonus :

- Décrivez toute la pile dans un `compose.yaml` (avec `depends_on` sur la santé de la base) et démarrez-la avec `podman compose`. Comment y passez-vous le mot de passe ?
- Que faudrait-il pour que la boutique redémarre toute seule après un redémarrage de `cp1` ? (réponse complète au chapitre 4)

> Images utiles : `docker.io/library/postgres:17-alpine`, `cp1:5000/backend:1.0`, `docker.io/nginxinc/nginx-unprivileged:1.28-alpine`, `docker.io/library/alpine:3.22` (client de test).
