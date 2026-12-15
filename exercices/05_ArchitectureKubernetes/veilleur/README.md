# Exercice — Veilleur (Python)

Technologie : Python 3.13, **bibliothèque standard uniquement** (aucune dépendance à installer). Un seul fichier, `app.py`, interprété : pas de compilation.

Commande d'exécution : `python app.py`

Port : **8080** (modifiable par `PORT`)

Utilisateur : l'application n'a besoin d'aucun droit particulier et n'écrit aucun fichier : elle peut (et doit) tourner sous un utilisateur non root.

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `PORT` | Port d'écoute | `8080` |
| `MESSAGE` | Message affiché par l'application | `Tout va bien.` |
| `NODE_NAME` | Nom du nœud qui exécute l'instance (facultatif) | `inconnu` |
| `POD_NAMESPACE` | Namespace de l'instance (facultatif) | `inconnu` |

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/` | Une ligne de texte : version, pod, nœud, nombre de requêtes servies |
| GET | `/api/info` | Les mêmes informations en JSON, avec l'adresse IP, l'UID, l'heure de démarrage et l'adresse du client |
| GET | `/health` | Santé (`ok`) |
| GET | `/crash` | Simule une **panne** : le processus s'arrête avec le code 1 |

Chaque requête est journalisée sur la sortie standard. Le compteur de requêtes et l'heure de démarrage sont en mémoire : ils repartent de zéro à chaque redémarrage du processus.

> Pour que l'application connaisse son nœud et son namespace, Kubernetes peut lui transmettre ces informations (*Downward API*) en ajoutant ce bloc au conteneur dans le manifeste :
>
> ```yaml
>         env:
>         - name: NODE_NAME
>           valueFrom:
>             fieldRef:
>               fieldPath: spec.nodeName
>         - name: POD_NAMESPACE
>           valueFrom:
>             fieldRef:
>               fieldPath: metadata.namespace
> ```

## Contexte

L'équipe d'exploitation veut un petit service témoin, déployé sur le cluster du labo, pour vérifier d'un coup d'œil où tournent les instances et comment le cluster réagit aux pannes. Elle vous confie le code et vous demande de le livrer sous forme d'image dans le registre `cp1:5000`, puis de le déployer dans un namespace dédié, `veilleur`.

## Travail demandé

1. Écrivez un `Containerfile` (base `python:3.13-slim`, utilisateur non root), construisez l'image `veilleur:1.0` sur `cp1` et publiez-la sous `cp1:5000/veilleur:1.0`. Vérifiez sa présence dans le registre **sans** la retélécharger.
2. Créez le namespace `veilleur`, puis lancez **un pod seul** de façon impérative (`kubectl run`). Sur quel nœud tourne-t-il ? Quelle est son adresse ? Interrogez `/api/info` depuis `node1` et consultez ses journaux. Pourquoi le nœud vaut-il `inconnu` ?
3. Appelez `/crash`. Que devient le pod ? Qui a réagi, et comment le voyez-vous ? Le compteur de requêtes a-t-il été conservé ?
4. Supprimez le pod. Revient-il ? Pourquoi ?
5. Passez au **déclaratif** : générez (sans le créer) le manifeste d'un Deployment `veilleur` de **3 répliques**, enregistrez-le dans `~/veilleur/deploiement.yaml`, ajoutez-y le bloc `env` de la fiche technique et un `MESSAGE` de votre choix, puis appliquez-le. Interrogez `/api/info` de chaque pod : sur quels nœuds sont-ils ?
6. Supprimez un des pods, puis appelez `/crash` sur un autre. Comparez les deux réactions (nom du pod, adresse, `RESTARTS`).
7. Retrouvez la **chaîne de propriété** d'un pod du Deployment : qui l'a créé, et qui a créé ce créateur ? (indice : `metadata.ownerReferences`)
8. Passez à 5 répliques **en modifiant le fichier**, et appliquez. Quelle différence avec `kubectl scale` ?

Bonus :

- Affichez un tableau `POD | NŒUD | IP | REDÉMARRAGES` des pods du namespace avec `custom-columns`.
- Retrouvez avec `kubectl get --raw` l'URL de l'API qui renvoie le Deployment `veilleur`, et extrayez-en `status.readyReplicas` avec `jq`.
- Arrêtez le plan de contrôle (`sudo systemctl stop k3s` sur `cp1`) : les veilleurs répondent-ils toujours ? Le compteur de requêtes continue-t-il d'augmenter ? Redémarrez k3s.

> Images utiles : `docker.io/library/python:3.13-slim` (base), `docker.io/library/alpine:3.22` ou `curl` depuis un nœud pour les tests.
