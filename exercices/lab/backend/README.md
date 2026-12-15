# Exercice — Backend « Balrog » (Node.js + PostgreSQL)

Technologie : Node.js 22 (Express + TypeORM, langage TypeScript exécuté directement par `ts-node`)

Installation des dépendances : copier `package.json` et `package-lock.json` dans le dossier du projet, puis lancer `npm install`.

> Les dépendances de développement (`ts-node`, `typescript`…) sont **nécessaires à l'exécution** : `npm start` lance `ts-node src/index.ts`, qui compile le TypeScript à la volée. Il ne faut donc pas les exclure (`--omit=dev`).

Commande d'exécution : `npm start`

Port : 3000

## Base de données

L'application a besoin d'une base **PostgreSQL** pour démarrer : si la base n'est pas joignable, l'erreur de connexion est affichée et l'application s'arrête.

| Paramètre      | Valeur                        |
|----------------|-------------------------------|
| Moteur         | PostgreSQL                    |
| Hôte           | `db` (nom du conteneur PostgreSQL) |
| Port           | `5432` (fixé dans le code)    |
| Base           | `app`                         |
| Utilisateur    | `app`                         |
| Mot de passe   | `1234`                        |

Les tables sont créées automatiquement au démarrage (`synchronize: true` dans `src/data-source.ts`).

Variables d'environnement (obligatoires) :

| Variable      | Rôle                         | Valeur attendue |
|---------------|------------------------------|-----------------|
| `DB_HOST`     | Nom d'hôte de PostgreSQL     | `db`            |
| `DB_NAME`     | Nom de la base               | `app`           |
| `DB_USER`     | Utilisateur                  | `app`           |
| `DB_PASSWORD` | Mot de passe                 | `1234`          |

> Passez ces variables au conteneur (`-e` ou `--env-file`). Un fichier `.env` copié dans l'image n'est **pas** pris en compte : la configuration de la base est lue avant le chargement de `dotenv`.

L'image officielle `postgres` crée la base et l'utilisateur au premier démarrage grâce à ses variables `POSTGRES_DB`, `POSTGRES_USER` et `POSTGRES_PASSWORD`.

## Points d'accès principaux

| Méthode | URL               | Authentification |
|---------|-------------------|------------------|
| POST    | `/users/register` | non              |
| POST    | `/users/login`    | non (renvoie un jeton JWT) |
| GET     | `/items`          | non              |
| GET     | `/items/{id}`     | non              |
| GET     | `/basket`         | jeton (`Authorization: Bearer <jeton>`) |
| PUT     | `/basket/add`     | jeton            |
| POST/PUT/DELETE | `/items…` | jeton          |

## Travail demandé

1. Écrivez un `Dockerfile` qui permet de lancer cette application dans un conteneur.
2. Construisez l'image `balrog-backend:1.0`.
3. Créez un réseau Docker, puis lancez sur ce réseau :
   - un conteneur PostgreSQL nommé `db` (base `app`, utilisateur `app`, mot de passe `1234`) ;
   - un conteneur de l'application, publié sur le port 3000 de votre machine, avec les variables `DB_*`.
4. Testez l'API :

   ```bash
   curl http://localhost:3000/items
   curl -X POST http://localhost:3000/users/register -H 'Content-Type: application/json' \
        -d '{"username": "test", "useremail": "test@test.be", "userdescription": "stagiaire", "userpassword": "test"}'
   curl -X POST http://localhost:3000/users/login -H 'Content-Type: application/json' \
        -d '{"username": "test", "userpassword": "test"}'
   ```

Bonus :

- Ajoutez un fichier `.dockerignore` (au minimum `node_modules/`).
- Rendez les données de PostgreSQL persistantes avec un volume, puis vérifiez qu'elles survivent à la suppression du conteneur `db`.
