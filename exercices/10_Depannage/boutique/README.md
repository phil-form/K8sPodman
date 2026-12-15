# Exercice — Boutique en panne (dépannage)

Technologie : la boutique des saisons précédentes : PostgreSQL 17, API Node.js (`cp1:5000/backend:1.0`), frontend nginx (`cp1:5000/boutique-web:1.0`). Les manifestes sont fournis dans le dossier [`manifestes/`](manifestes/) : `config.yaml`, `db.yaml`, `api.yaml`, `web.yaml`, `ingress.yaml`.

## Fiche technique (rappel)

| Tier | Image | Écoute sur | Santé | Consommation mesurée |
|---|---|---|---|---|
| `db` | `docker.io/library/postgres:17-alpine` | 5432 | `pg_isready` | ≈ 30 Mi |
| `api` | `cp1:5000/backend:1.0` | 3000 | `GET /items` (lit la base) | ≈ 220 Mi |
| `web` | `cp1:5000/boutique-web:1.0` | 8080 | `GET /health` → `ok` | ≈ 5 Mi |

- L'API lit `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` ; elle **se termine (code 0)** si elle ne joint pas la base.
- Le frontend relaie `/api/…` vers `BACKEND_HOST:BACKEND_PORT` ; `GET /info` indique le pod qui répond.
- Le stockage du cluster : classe `local-path` (k3s).
- La boutique doit être publiée sur **`http://boutique10.192.168.56.121.nip.io`**.

## Contexte

Un collègue a écrit ces manifestes un vendredi soir, à partir de ceux de la saison 5 et d'un autre projet, sans pouvoir les tester. Lundi matin, la mise en production échoue : rien ne fonctionne. L'application elle-même n'a **pas** changé : toutes les erreurs sont dans les manifestes. Il y en a **sept**.

Votre mission : remettre la boutique en service **en partant des symptômes**, avec la méthode du chapitre (`get` → `describe` → `logs` → `events`, client de test, `kubectl debug`), puis rédiger le compte rendu d'incident. Tout se fait dans le namespace **`boutique10`**, depuis `cp1`.

## Travail demandé

1. Déployez la boutique telle qu'elle a été livrée :

   ```bash
   cd ~/exercices/10_Depannage/boutique
   kubectl create namespace boutique10
   kubectl -n boutique10 create secret generic db-creds --from-literal=DB_USER=boutique --from-literal=DB_NAME=boutique --from-literal=DB_PASSWORD="$(openssl rand -base64 18)"
   kubectl -n boutique10 apply -f manifestes/
   ```

   Attendez une minute. Dressez l'**état des lieux** : l'état de chaque pod, de la PVC, de l'Ingress, et ce que voit un client :

   ```bash
   curl -s -w ' [%{http_code}]\n' http://boutique10.192.168.56.121.nip.io/
   curl -s -w ' [%{http_code}]\n' http://boutique10.192.168.56.121.nip.io/api/items
   ```

2. Trouvez et corrigez les pannes **une par une**. Pour chacune, notez :
   - le **symptôme** (ce que montre `kubectl get` ou `curl`) ;
   - la **preuve** : la commande et le message exact qui désignent la cause ;
   - la **cause** et la **correction** (dans le fichier, puis `kubectl apply`).

   Certaines pannes en **cachent** d'autres : une fois la première corrigée, la suivante apparaît. Ne lisez pas les manifestes pour « chercher l'erreur » : laissez le cluster vous dire où regarder.
3. Répondez au fil de l'eau :
   - Une correction a été **refusée** par `kubectl apply`. Laquelle, pourquoi, et comment l'avez-vous appliquée ? Qu'avez-vous dû supprimer ?
   - Après la correction de l'image de l'API, des pods en `ImagePullBackOff` sont restés là un long moment. Pourquoi Kubernetes ne les a-t-il pas supprimés tout de suite ?
   - Après la correction de la ConfigMap, avez-vous dû redémarrer l'API ? Pourquoi ?
   - Vous avez vu des réponses **404**, **503**, **502** (et peut-être **504**). Pour chacune : **qui** l'a produite (Traefik ou nginx du frontend) et que signifie-t-elle ?
4. La boutique fonctionne : créez un compte et un article, et vérifiez qu'ils sont servis par `/api/items`. Comparez vos fichiers corrigés avec la version d'origine (`diff`) : retrouvez-vous bien sept corrections ?
5. Rédigez le **compte rendu d'incident** (`incident.md`), à remettre à l'équipe :

   ```markdown
   # Incident — mise en production de la boutique (boutique10)

   ## Résumé
   (2-3 phrases : ce qui s'est passé, impact, durée)

   ## Chronologie
   | Heure | Constat / action |

   ## Pannes et corrections
   | # | Symptôme | Preuve (commande → message) | Cause | Correction |

   ## Prévention
   (ce qui aurait évité chaque panne avant la mise en production)
   ```

Bonus :

- `kubectl apply --dry-run=server -f manifestes/` aurait-il détecté une seule de ces pannes ? Et `kubectl diff` ? Qu'est-ce qui les aurait détectées ?
- Écrivez un script `recette.sh` qui vérifie la boutique de bout en bout (pods prêts, `/health`, `/api/items` en 200) et renvoie un code de sortie non nul en cas d'échec : il pourra être lancé après chaque déploiement.
- Le pod de l'API redémarre en boucle sans laisser de journaux utiles (`OOMKilled` en une seconde). Comment auriez-vous confirmé la cause sans `describe` ? (indice : `kubectl get pod … -o jsonpath`, chapitre 10.2.3)

> Images utiles : celles de la fiche. Outils : `kubectl`, `curl`, `busybox:1.37` pour un client de test. Les images disponibles pour l'API se lisent dans le registre : `curl -s http://cp1:5000/v2/backend/tags/list`.
