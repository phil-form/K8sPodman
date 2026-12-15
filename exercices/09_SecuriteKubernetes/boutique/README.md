# Exercice — Boutique, saison 6 : sécuriser (PostgreSQL + Node.js + nginx)

Technologie : application 3 tiers déjà déployée sur Kubernetes aux chapitres 6 à 8 : **PostgreSQL 17**, **API Node.js 22**, **frontend nginx**, publiée par **Traefik** (Ingress).

Point de départ : les manifestes du dossier [`depart/`](depart/) : la saison 5 (chapitre 8 : sondes, ressources, Ingress), sans l'autoscaling ni la sauvegarde, avec 2 répliques d'API et l'Ingress sur `boutique9.192.168.56.121.nip.io`. Namespace de travail : **`boutique9`**.

## Fiche technique

| Composant | Image | Utilisateur de l'image | Port | Écrit dans… |
|---|---|---|---|---|
| `db` (StatefulSet) | `docker.io/library/postgres:17-alpine` | root au démarrage, puis `postgres` (**UID 70**) | 5432 | le volume de données (`/var/lib/postgresql/data`), son socket et son verrou (`/var/run/postgresql`), `/tmp` |
| `api` (Deployment, 2 répliques) | `cp1:5000/backend:1.0` | **root** (image non durcie, construite sur `node:22`, qui contient l'utilisateur `node`, **UID 1000**) | 3000 | `/tmp` (caches de compilation de `ts-node`) |
| `web` (Deployment, 2 répliques) | `cp1:5000/boutique-web:1.0` | `nginx` (**UID 101**) | 8080 | `/etc/nginx/conf.d` (configuration **générée au démarrage** à partir d'un modèle), `/tmp` |

| Flux nécessaire | Protocole |
|---|---|
| Traefik (namespace `kube-system`, label `app.kubernetes.io/name: traefik`) → `web` | TCP 8080 |
| `web` → `api` | TCP 3000 |
| `api` → `db` | TCP 5432 |
| Tous → CoreDNS (namespace `kube-system`, label `k8s-app: kube-dns`) | UDP et TCP 53 |

Aucun des trois composants n'appelle l'API Kubernetes. Le site est publié sur `http://boutique9.192.168.56.121.nip.io/`.

Identifiants de la base : Secret `db-creds` (clés `DB_USER`, `DB_NAME`, `DB_PASSWORD`), à créer comme au chapitre 7 :

```bash
kubectl create namespace boutique9
kubectl -n boutique9 create secret generic db-creds --from-literal=DB_USER=boutique \
  --from-literal=DB_NAME=boutique --from-literal=DB_PASSWORD="$(openssl rand -base64 18)"
kubectl -n boutique9 apply -f depart/
```

## Contexte

Un audit de sécurité vient de rendre son rapport sur la boutique : « Les conteneurs tournent en root, avec toutes les capabilities par défaut et sans filtrage des appels système. Chaque pod reçoit un jeton d'accès à l'API dont il n'a pas l'usage. N'importe quel pod du cluster peut se connecter à la base de données. L'équipe de support utilise le compte administrateur du cluster pour consulter les journaux. » Vous devez corriger tout cela **sans interrompre le service**.

## Travail demandé

1. **État des lieux.** Déployez le point de départ, vérifiez que le site fonctionne. Pour chaque composant, relevez l'UID du conteneur et la présence d'un jeton d'API monté. Sans rien modifier, déterminez quels pods seraient refusés si le namespace passait en Pod Security `restricted`, et pourquoi. Et en `baseline` ?
2. **Imposer la règle.** Passez le namespace en `restricted` (en `enforce`, `warn` et `audit`), **en déclaratif** (un fichier `namespace.yaml`). Les pods existants s'arrêtent-ils ? Faites un `kubectl rollout restart` du frontend : que se passe-t-il, et le site reste-t-il accessible ? Pourquoi ? Revenez en arrière.
3. **Comptes de service.** Créez un ServiceAccount par composant (`db`, `api`, `web`), sans montage de jeton, et utilisez-les.
4. **Frontend.** Durcissez `web` pour qu'il soit accepté en `restricted`, avec en plus un système de fichiers racine en **lecture seule**. Où faut-il pouvoir écrire ? Vérifiez que le site et l'annonce (`/annonce/`) fonctionnent.
5. **Base de données.** Durcissez `db` de la même façon : elle doit tourner directement sous l'UID 70, sans passer par root. Les données existantes sont-elles conservées ? Le mot de passe (monté en fichier, mode `0400`) reste-t-il lisible ? Vérifiez ensuite que votre manifeste fonctionne aussi sur un **volume neuf** (supprimez le namespace et redéployez tout) : si ce n'est pas le cas, lisez le journal de `db-0` et corrigez (la documentation de l'image `postgres` propose une solution).
6. **API.** Ajoutez `runAsNonRoot: true` (et le reste du `securityContext`) **sans** préciser d'utilisateur. Que se passe-t-il ? Le site est-il interrompu ? Corrigez sans reconstruire l'image.
7. **Réseau.** Écrivez les NetworkPolicies : tout interdire dans le namespace, puis n'autoriser que les flux de la fiche technique. Vérifiez au moins : le site fonctionne (inscription, connexion, ajout d'un article) ; `web` ne peut **pas** joindre `db` ; `api` ne peut **pas** sortir vers Internet ; un pod d'un **autre** namespace ne peut **pas** joindre `api`.
8. **Support en lecture seule.** Créez un ServiceAccount `lecteur` qui peut tout **lire** dans `boutique9` (pods, journaux, NetworkPolicies…) sauf les Secrets, et rien modifier. Construisez-lui un kubeconfig `support.kubeconfig` (jeton valable 1 h, **jamais affiché**), et vérifiez ce qu'il peut et ne peut pas faire.

Bonus :

- Que se passe-t-il pour le site si la politique de `web` n'autorise pas Traefik ? Faites l'essai avec les pods `web` existants, puis après un `rollout restart`. Expliquez la différence.
- Construisez une image **`cp1:5000/backend:1.1`** durcie à partir des sources du backend (labo de la formation : `~/demos/apps/backend` ; labo personnel : `~/exercices/backend`) : base `node:22-slim`, utilisateur **numérique** non root. Déployez-la sans `runAsUser`. Comparez taille et vulnérabilités (Trivy, chapitre 9.4.1) avec la 1.0.

> Images utiles : celles de la fiche technique, `docker.io/library/busybox:1.37` (pod de test dans un autre namespace), `docker.io/aquasec/trivy:latest` (bonus).
