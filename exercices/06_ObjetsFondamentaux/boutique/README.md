# Exercice — Boutique, saison 3 (premier déploiement Kubernetes)

Technologie : la même application 3 tiers qu'aux chapitres [3](../../03_PodmanQuotidien/boutique/README.md) et [4](../../04_PodsSystemd/boutique/README.md) : PostgreSQL 17, API Node.js (`cp1:5000/backend:1.0`), frontend nginx (`cp1:5000/boutique-web:1.0`). Les images sont dans le registre du labo : rien à construire.

## Fiche technique (rappel)

| Tier | Image | Écoute sur | Variables |
|---|---|---|---|
| `db` | `docker.io/library/postgres:17-alpine` | 5432 | `POSTGRES_DB=boutique`, `POSTGRES_USER=boutique`, `POSTGRES_PASSWORD` |
| `api` | `cp1:5000/backend:1.0` | 3000 | `DB_HOST`, `DB_NAME=boutique`, `DB_USER=boutique`, `DB_PASSWORD` (**obligatoires**) |
| `web` | `cp1:5000/boutique-web:1.0` | **8080** | `BACKEND_HOST` (défaut `api`), `BACKEND_PORT` (défaut `3000`) |

- L'API est **sans état** (tout est en base) ; elle **se termine avec le code 0** si la base est injoignable à son démarrage.
- Le frontend relaie `/api/…` vers l'API ; `GET /health` répond `ok` ; `GET /info` indique le pod qui a répondu.
- Points d'accès de l'API, relayés par le frontend sous `/api/…` (corps JSON) :

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/items` | Liste des articles |
| POST | `/users/register` | Créer un compte (`username`, `userpassword`, `useremail`, `userdescription`) |
| POST | `/users/login` | Connexion (`username`, `userpassword`) : renvoie un jeton (`token`) |
| POST | `/items` | Ajouter un article (`name`, `price`, `quantity`, `description`) ; en-tête `Authorization: Bearer <jeton>` |
| GET / PUT | `/basket`, `/basket/add` | Panier (jeton) |

## Contexte

Le pod Podman de la saison 2 ne tourne que sur `node1`, en un seul exemplaire. L'équipe veut maintenant la boutique sur le **cluster** : chaque tier dans ses propres pods, l'API et le frontend en **deux répliques**, le tout joignable depuis l'extérieur sur le port **30080** de n'importe quel nœud.

Pour cette première étape, on se limite aux objets du chapitre 6 : **pas de Secret ni de volume** (le mot de passe est écrit en clair dans les manifestes, et les données de la base ne sont pas persistées). Le chapitre 7 corrigera ces deux points.

Tout se fait dans le namespace **`boutique`**, depuis `cp1`.

## Travail demandé

1. Créez le namespace `boutique`. Écrivez trois fichiers, `db.yaml`, `api.yaml` et `web.yaml`, contenant chacun un **Deployment** et un **Service**. Choisissez des **labels** qui permettent de sélectionner toute la boutique, ou un seul tier. Quels types de Service choisissez-vous pour chaque tier ? Pourquoi ?
2. **Avant** la base, appliquez seulement `api.yaml`. Observez les pods pendant une minute. Que se passe-t-il ? Pourquoi l'état n'est-il pas `Error` ? (indices : `kubectl logs`, et la rubrique `Last State` de `kubectl describe pod`)
3. Appliquez `db.yaml`. Les pods de l'API finissent-ils par démarrer seuls ? Combien de temps faut-il ? Accélérez si besoin, **sans** supprimer le Deployment.
4. Appliquez `web.yaml` et testez depuis l'extérieur, sur **les trois nœuds** :

   ```bash
   curl -s http://192.168.56.121:30080/health
   curl -s http://192.168.56.122:30080/info
   curl -s http://192.168.56.123:30080/api/items
   ```

   Créez un compte, connectez-vous et ajoutez un article (navigateur ou `curl`).
5. Sur quels nœuds sont répartis les pods ? Interrogez `/info` une dizaine de fois : quels pods répondent ? Les répliques de l'API sont-elles toutes utilisées ? Comment le vérifier ?
6. Depuis un pod de test, résolvez `api`, `api.boutique` et `api.boutique.svc.cluster.local`. Quelle adresse obtenez-vous ? Est-ce celle d'un pod ?
7. Au chapitre 3, recréer l'API cassait le frontend (nginx gardait l'ancienne adresse). **Supprimez tous les pods de l'API** et vérifiez que le frontend continue de fonctionner. Pourquoi le problème a-t-il disparu ?
8. Supprimez le pod de la base. Que devient l'article créé à l'étape 4 ? Et le compte ? Expliquez.
9. Passez le frontend à **3** répliques puis l'API à **0**. Que renvoie `/api/items` ? Que montre la liste des **EndpointSlices** du Service `api` ? Remettez 2 répliques.

Bonus :

- Affichez en une commande tous les objets de la boutique, puis seulement ceux du tier `api`, grâce aux labels.
- Pourquoi n'a-t-on pas mis 2 répliques à la base de données ? Que se passerait-il ?
- Videz `node2` (`kubectl drain`) : la boutique reste-t-elle disponible ? Remettez `node2` en service.
- Comparez avec la saison 2 : qu'est-ce que Kubernetes apporte ici que Podman n'apportait pas ? Qu'est-ce qui manque encore ?

> Images utiles : `docker.io/library/postgres:17-alpine`, `cp1:5000/backend:1.0`, `cp1:5000/boutique-web:1.0`, `docker.io/library/alpine:3.22` (pod de test).
