# Chapitre 6 — Objets fondamentaux

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - écrire le **manifeste** d'un pod et en suivre le **cycle de vie** (phases, états, politique de redémarrage) ;
> - déployer une application avec un **Deployment**, comprendre le rôle du **ReplicaSet**, et la mettre à l'échelle ;
> - exposer des pods avec un **Service** : `ClusterIP` et **DNS interne**, `NodePort`, `LoadBalancer`, et lire ses **EndpointSlices** ;
> - organiser le cluster avec les **namespaces**, les **labels** et les **annotations** ;
> - contrôler le **placement** des pods, mettre un nœud en **maintenance** (`cordon`, `drain`) et comprendre ce qui se passe quand un nœud **tombe**.

> 💡 Prérequis : [chapitre 5](05_ArchitectureKubernetes.md) (composants, réconciliation, `kubectl`). Ce chapitre reprend et approfondit les sections 15.2 et 15.4.1 de la formation Docker avancée. Les commandes se lancent sur **`cp1`**, dans un namespace dédié : `kubectl create namespace ch6`, puis `-n ch6` (ou `kubectl config set-context --current --namespace=ch6`).

---

## Sommaire

- [Les briques de base](#les-briques-de-base)
- [6.1. Pods](#61-pods)
  - [6.1.1. Le pod, plus petite unité déployable](#611-le-pod-plus-petite-unité-déployable)
  - [6.1.2. Manifestes YAML](#612-manifestes-yaml--apiversion-kind-metadata-spec)
  - [6.1.3. Cycle de vie et redémarrage](#613-cycle-de-vie-et-redémarrage)
- [6.2. Deployments et ReplicaSets](#62-deployments-et-replicasets)
  - [6.2.1. Réplicas et auto-réparation](#621-réplicas-et-auto-réparation)
  - [6.2.2. Mise à l'échelle](#622-mise-à-léchelle)
- [6.3. Services](#63-services)
  - [6.3.1. ClusterIP et DNS interne](#631-clusterip-et-dns-interne)
  - [6.3.2. NodePort et LoadBalancer (ServiceLB)](#632-nodeport-et-loadbalancer-servicelb)
  - [6.3.3. Endpoints et EndpointSlices](#633-endpoints-et-endpointslices)
- [6.4. Organisation](#64-organisation)
  - [6.4.1. Namespaces](#641-namespaces)
  - [6.4.2. Labels, sélecteurs et annotations](#642-labels-sélecteurs-et-annotations)
- [6.5. Les nœuds](#65-les-nœuds)
  - [6.5.1. Placement des pods](#651-placement-des-pods)
  - [6.5.2. `cordon`, `drain`, `uncordon`](#652-cordon-drain-uncordon--maintenance-dun-nœud)
  - [6.5.3. Perte d'un nœud](#653-perte-dun-nœud--notready-taints-et-évacuation)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Les briques de base

Une application sur Kubernetes s'assemble presque toujours avec les mêmes trois briques, reliées par des **labels** :

```
                    Service « web »  (IP et nom DNS stables)
                    selector: app=web
                          │  répartit le trafic sur les pods qui portent app=web
          ┌───────────────┼───────────────┐
          ▼               ▼               ▼
     ┌─────────┐     ┌─────────┐     ┌─────────┐
     │ Pod     │     │ Pod     │     │ Pod     │   labels: app=web
     │ app=web │     │ app=web │     │ app=web │   (créés et remplacés par le ReplicaSet)
     └─────────┘     └─────────┘     └─────────┘
          ▲               ▲               ▲
          └─────── ReplicaSet (3 répliques) ◀── Deployment « web » (image, stratégie de mise à jour)
```

| Brique | Rôle | Équivalent Podman / Compose |
|---|---|---|
| **Pod** | Un ou plusieurs conteneurs qui partagent réseau et volumes | Pod Podman (chapitre 4) |
| **Deployment** (+ ReplicaSet) | N copies identiques d'un pod, toujours maintenues, mises à jour progressivement | `deploy.replicas` de Compose, en mieux |
| **Service** | Nom et adresse **stables** devant un ensemble de pods, avec répartition de charge | Nom DNS d'un conteneur sur un réseau Podman, mais **stable** |

---

## 6.1. Pods

### 6.1.1. Le pod, plus petite unité déployable

Kubernetes ne manipule jamais un conteneur seul : l'unité est le **pod**, exactement comme dans Podman (chapitre 4). Tous les conteneurs d'un pod :

- tournent sur le **même nœud** ;
- partagent la **même adresse IP** et se joignent par **`localhost`** ;
- peuvent partager des **volumes** ;
- naissent et meurent **ensemble**.

Chaque pod reçoit une IP du réseau des pods (`10.42.x.y` dans le labo), joignable depuis **tous** les nœuds et tous les pods du cluster, sans traduction d'adresse : c'est le contrat du plugin réseau (CNI).

**Un conteneur ou plusieurs ?** La règle par défaut : **un conteneur principal par pod**. On ajoute un second conteneur seulement s'il est **indissociable** du premier :

| Motif | Exemple |
|---|---|
| ***Sidecar*** | Collecteur de journaux, proxy (maillage de services), agent qui recharge une configuration |
| ***Init container*** | Tâche **préalable** qui doit se terminer avant le démarrage des conteneurs : préparer des fichiers, attendre une dépendance, migrer un schéma |

```yaml
# ~/demos/06/duo.yaml (extrait)
spec:
  initContainers:
    - name: preparation               # s'exécute d'abord, jusqu'au bout
      image: docker.io/library/busybox:1.37
      command: ["sh", "-c", "echo \"<h1>Préparé par l'init container</h1>\" > /site/index.html; sleep 10"]
      volumeMounts: [{ name: site, mountPath: /site }]
  containers:
    - name: web                       # sert la page préparée
      image: docker.io/library/nginx:1.28-alpine
      volumeMounts: [{ name: site, mountPath: /usr/share/nginx/html }]
    - name: sonde                     # sidecar : interroge nginx par localhost
      image: docker.io/library/busybox:1.37
      command: ["sh", "-c", "trap 'exit 0' TERM; while true; do wget -qO- http://localhost/; sleep 5 & wait; done"]
  volumes:
    - name: site
      emptyDir: {}                    # volume vide, partagé, qui vit le temps du pod (chapitre 7)
```

```bash
kubectl -n ch6 apply -f ~/demos/06/duo.yaml
kubectl -n ch6 get pod duo
sleep 15; kubectl -n ch6 get pod duo
kubectl -n ch6 logs duo -c sonde --tail=1
```

```
NAME   READY   STATUS     RESTARTS   AGE
duo    0/2     Init:0/1   0          8s
NAME   READY   STATUS    RESTARTS   AGE
duo    2/2     Running   0          24s
<h1>Préparé par l'init container</h1>
```

`Init:0/1` : aucun des init containers n'est encore terminé. `2/2` : deux conteneurs prêts. Avec plusieurs conteneurs, `-c` choisit celui dont on veut les journaux (ou le shell avec `kubectl exec -c`).

> 📌 **À retenir** : on ne met **pas** une application 3 tiers dans un pod. Chaque tier dans ses propres pods, pour pouvoir les mettre à l'échelle, les mettre à jour et les redémarrer indépendamment (c'est la différence avec la saison 2 de la boutique, au chapitre 4).

### 6.1.2. Manifestes YAML : `apiVersion`, `kind`, `metadata`, `spec`

Tout objet Kubernetes se décrit par un manifeste qui a toujours la même forme :

```yaml
apiVersion: v1                 # groupe/version de l'API (chapitre 5 : kubectl api-resources)
kind: Pod                      # type d'objet
metadata:                      # identité
  name: web                    #   nom, unique par type et par namespace
  labels:                      #   étiquettes, pour sélectionner (6.4.2)
    app: web
spec:                          # état VOULU, propre à chaque type (kubectl explain pod.spec)
  containers:
    - name: nginx
      image: docker.io/library/nginx:1.28-alpine
      ports:
        - containerPort: 80    # documentation : n'ouvre ni ne publie rien
```

```bash
kubectl -n ch6 apply -f ~/demos/06/pod.yaml
kubectl -n ch6 get pod web -o wide
kubectl -n ch6 describe pod web | sed -n '/^Events/,$p'
```

```
NAME   READY   STATUS    RESTARTS   AGE   IP           NODE    NOMINATED NODE   READINESS GATES
web    1/1     Running   0          11s   10.42.1.34   node1   <none>           <none>
Events:
  Type    Reason     Age   From               Message
  ----    ------     ----  ----               -------
  Normal  Scheduled  17s   default-scheduler  Successfully assigned ch6/web to node1
  Normal  Pulled     19s   kubelet            spec.containers{nginx}: Container image "docker.io/library/nginx:1.28-alpine" already present on machine and can be accessed by the pod
  Normal  Created    19s   kubelet            spec.containers{nginx}: Container created
  Normal  Started    19s   kubelet            spec.containers{nginx}: Container started
```

Les **événements** racontent le parcours du chapitre 5 : le **scheduler** choisit `node1`, puis le **kubelet** de `node1` fait tirer l'image et démarrer le conteneur.

Beaucoup de champs ont une **valeur par défaut**, remplie par l'API à la création :

```bash
kubectl -n ch6 get pod web -o jsonpath='{.spec.restartPolicy} {.spec.terminationGracePeriodSeconds} {.spec.dnsPolicy} {.spec.serviceAccountName} {.status.qosClass}{"\n"}'
```

```
Always 30 ClusterFirst default BestEffort
```

| Champ | Défaut | Sens |
|---|---|---|
| `restartPolicy` | `Always` | Relancer les conteneurs qui s'arrêtent (6.1.3) |
| `terminationGracePeriodSeconds` | `30` | Délai entre `SIGTERM` et `SIGKILL` à l'arrêt |
| `dnsPolicy` | `ClusterFirst` | Résolution par le DNS du cluster (6.3.1) |
| `serviceAccountName` | `default` | Identité du pod auprès de l'API (chapitre 9) |
| `qosClass` | `BestEffort` | Aucune ressource réservée (chapitre 8) |

> 💡 **`apply` ou `create` ?** `kubectl create -f` crée l'objet et échoue s'il existe. `kubectl apply -f` crée **ou met à jour** l'objet pour qu'il corresponde au fichier : c'est la commande **déclarative**, à rejouer autant de fois qu'on veut. On l'utilise presque toujours.

### 6.1.3. Cycle de vie et redémarrage

Un pod passe par des **phases** (`status.phase`), et chacun de ses conteneurs a son propre **état** :

| Phase | Sens |
|---|---|
| `Pending` | Accepté, mais pas encore en marche : pas encore placé, image en cours de téléchargement, init containers… |
| `Running` | Placé sur un nœud, au moins un conteneur tourne (ou redémarre) |
| `Succeeded` | Tous les conteneurs se sont terminés avec le code **0**, et ne seront pas relancés |
| `Failed` | Tous les conteneurs sont terminés, au moins un en **échec**, et ne seront pas relancés |
| `Unknown` | Le nœud ne répond plus : état inconnu (6.5.3) |

La colonne `STATUS` de `kubectl get pods` affiche une synthèse plus parlante : `ContainerCreating`, `Running`, `Completed`, `Error`, `CrashLoopBackOff`, `ImagePullBackOff`, `Terminating`… (chapitre 10).

La **politique de redémarrage** (`spec.restartPolicy`) dit au **kubelet** quoi faire quand un conteneur s'arrête :

| `restartPolicy` | Code de sortie 0 | Code ≠ 0 | Pour |
|---|---|---|---|
| `Always` (défaut) | Relancé | Relancé | Services (serveurs web, API…) |
| `OnFailure` | Terminé | Relancé | Tâches qui doivent réussir (Jobs, chapitre 8) |
| `Never` | Terminé | Terminé | Tâches ponctuelles, débogage |

```bash
kubectl -n ch6 apply -f ~/demos/06/echecs.yaml     # même conteneur qui échoue (exit 1), 3 politiques, + une tâche qui réussit
sleep 6; kubectl -n ch6 get pods
sleep 40; kubectl -n ch6 get pods
kubectl -n ch6 get pods -o custom-columns=POD:.metadata.name,PHASE:.status.phase
```

```
NAME              READY   STATUS      RESTARTS      AGE
echec-always      0/1     Error       1 (9s ago)    12s
echec-never       0/1     Error       0             12s
echec-onfailure   0/1     Error       1 (11s ago)   12s
tache             0/1     Completed   0             12s
web               1/1     Running     0             40s
NAME              READY   STATUS      RESTARTS      AGE
echec-always      0/1     Error       3 (39s ago)   58s
echec-never       0/1     Error       0             58s
echec-onfailure   0/1     Error       3 (42s ago)   58s
tache             0/1     Completed   0             58s
web               1/1     Running     0             86s
POD               PHASE
echec-always      Running
echec-never       Failed
echec-onfailure   Running
tache             Succeeded
web               Running
```

Les conteneurs relancés le sont avec un délai **croissant** (*back-off* : 10 s, 20 s, 40 s… jusqu'à 5 min). Entre deux tentatives, le pod affiche **`CrashLoopBackOff`** (ou `Error` juste après l'arrêt), et sa phase reste `Running` :

```bash
kubectl -n ch6 describe pod echec-always | grep BackOff
```

```
  Warning  BackOff    19s (x3 over 63s)  kubelet            spec.containers{c}: Back-off restarting failed container c in pod echec-always_ch6(038efffb-c55e-4692-9f26-cfeeda50fab5)
```

> ⚠️ **Un pod seul n'est jamais recréé.** La politique de redémarrage agit sur les **conteneurs**, dans le pod, sur son nœud. Si le pod est **supprimé**, ou si son nœud disparaît, personne ne le recrée :
>
> ```bash
> kubectl -n ch6 delete pod web
> kubectl -n ch6 get pods web
> ```
>
> ```
> pod "web" deleted from ch6 namespace
> Error from server (NotFound): pods "web" not found
> ```
>
> C'est le rôle des **contrôleurs** : Deployment (6.2), StatefulSet (chapitre 7), Job, DaemonSet (chapitre 8). Un pod « nu » sert au test et au débogage.

---

## 6.2. Deployments et ReplicaSets

### 6.2.1. Réplicas et auto-réparation

Un **Deployment** décrit un **modèle de pod** (`template`) et un **nombre de répliques**. Il ne crée pas les pods lui-même : il crée un **ReplicaSet**, qui maintient le nombre de pods, et c'est le ReplicaSet qui crée les pods.

```yaml
# ~/demos/06/deploy.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  labels:
    app: web
spec:
  replicas: 3
  selector:                    # QUELS pods appartiennent à ce Deployment
    matchLabels:
      app: web
  template:                    # le modèle des pods à créer : un manifeste de pod sans apiVersion/kind
    metadata:
      labels:
        app: web               # doit correspondre au selector
    spec:
      containers:
        - name: nginx
          image: docker.io/library/nginx:1.28-alpine
          # Page qui affiche le nom du pod : pour voir la répartition de charge (6.3)
          command: ["sh", "-c", "echo \"Bonjour de $HOSTNAME\" > /usr/share/nginx/html/index.html; exec nginx -g 'daemon off;'"]
          ports:
            - containerPort: 80
```

```bash
kubectl -n ch6 apply -f ~/demos/06/deploy.yaml
kubectl -n ch6 get deploy,rs,pods -o wide
```

```
NAME                  READY   UP-TO-DATE   AVAILABLE   AGE   CONTAINERS   IMAGES                                SELECTOR
deployment.apps/web   3/3     3            3           12s   nginx        docker.io/library/nginx:1.28-alpine   app=web

NAME                             DESIRED   CURRENT   READY   AGE   CONTAINERS   IMAGES                                SELECTOR
replicaset.apps/web-6d8785cbd7   3         3         3       12s   nginx        docker.io/library/nginx:1.28-alpine   app=web,pod-template-hash=6d8785cbd7

NAME                       READY   STATUS    RESTARTS   AGE   IP           NODE    NOMINATED NODE   READINESS GATES
pod/web-6d8785cbd7-66dst   1/1     Running   0          12s   10.42.1.38   node1   <none>           <none>
pod/web-6d8785cbd7-kl4z6   1/1     Running   0          12s   10.42.2.32   node2   <none>           <none>
pod/web-6d8785cbd7-lswxk   1/1     Running   0          12s   10.42.0.38   cp1     <none>           <none>
```

Les noms racontent la filiation : `web` (Deployment) → `web-6d8785cbd7` (ReplicaSet, suffixe = empreinte du modèle, `pod-template-hash`) → `web-6d8785cbd7-66dst` (pod). Chaque pod porte une référence à son **propriétaire** :

```bash
kubectl -n ch6 get pods -o custom-columns=POD:.metadata.name,PROPRIÉTAIRE:.metadata.ownerReferences[0].name
```

```
POD                    PROPRIÉTAIRE
web-6d8785cbd7-66dst   web-6d8785cbd7
web-6d8785cbd7-kl4z6   web-6d8785cbd7
web-6d8785cbd7-lswxk   web-6d8785cbd7
```

| Objet | Rôle |
|---|---|
| **ReplicaSet** | Maintenir **N** pods qui correspondent au sélecteur : ni plus, ni moins |
| **Deployment** | Gérer les **versions** : à chaque changement du modèle, un **nouveau** ReplicaSet est créé et l'ancien réduit progressivement (mise à jour, *rollback* : chapitre 8) |

> 💡 On ne crée jamais de ReplicaSet à la main : on passe par un Deployment, qui ajoute la gestion des versions.

**Le sélecteur fait foi.** Le ReplicaSet compte les pods qui portent les **labels** du sélecteur, pas ceux qu'il a créés. Retirer un pod du compte suffit à en faire créer un autre :

```bash
kubectl -n ch6 label pod web-6d8785cbd7-b4tqh app=debug --overwrite
kubectl -n ch6 get pods -L app
kubectl -n ch6 get pods -l app=debug -o custom-columns=POD:.metadata.name,PROPRIÉTAIRE:.metadata.ownerReferences[0].name
```

```
pod/web-6d8785cbd7-b4tqh labeled
NAME                   READY   STATUS    RESTARTS   AGE   APP
web-6d8785cbd7-b4tqh   1/1     Running   0          24s   debug
web-6d8785cbd7-jn686   1/1     Running   0          8s    web
web-6d8785cbd7-kl4z6   1/1     Running   0          49s   web
web-6d8785cbd7-lswxk   1/1     Running   0          49s   web
POD                    PROPRIÉTAIRE
web-6d8785cbd7-b4tqh   <none>
```

Le pod `b4tqh` n'a plus le label `app=web` : le ReplicaSet l'a **libéré** (plus de propriétaire), en a créé un autre (`jn686`), et le pod libéré continue de tourner, orphelin. Technique utile pour **examiner** un pod défaillant sans qu'il soit remplacé ni qu'il reçoive du trafic.

### 6.2.2. Mise à l'échelle

```bash
kubectl -n ch6 scale deploy web --replicas=6
kubectl -n ch6 get pods -l app=web -o wide --no-headers | awk '{print $7}' | sort | uniq -c
```

```
deployment.apps/web scaled
      2 cp1
      2 node1
      2 node2
```

| Façon | Commande | Remarque |
|---|---|---|
| Impérative | `kubectl scale deploy web --replicas=5` | Rapide ; le fichier YAML n'est plus à jour |
| Déclarative | Modifier `replicas:` dans le fichier, puis `kubectl apply -f` | Le fichier reste la référence (versionnable) |
| Automatique | **HorizontalPodAutoscaler** selon la charge | Chapitre 8 |

> ⚠️ Mélanger les deux façons crée des surprises : après un `kubectl scale --replicas=6`, un `kubectl apply -f deploy.yaml` qui contient `replicas: 3` ramène à 3 pods (démonstration 3). Choisissez **une** source de vérité (idéalement le fichier, dans Git). Avec un autoscaler, on **retire** `replicas` du fichier.

Réduire le nombre de répliques supprime des pods ; les remettre à 0 arrête l'application **sans** supprimer sa définition (`kubectl scale --replicas=0`).

---

## 6.3. Services

Les pods sont **éphémères** : remplacés, déplacés, ils changent d'adresse IP à chaque fois. C'est exactement le problème rencontré au chapitre 3, quand nginx gardait l'ancienne adresse de l'API recréée. Le **Service** y répond : une **adresse et un nom stables**, devant un ensemble de pods choisis par **sélecteur de labels**, avec répartition de la charge.

| Type | Accessible depuis | Principe |
|---|---|---|
| **`ClusterIP`** (défaut) | L'intérieur du cluster | Une IP virtuelle + un nom DNS |
| **`NodePort`** | L'extérieur, `IP-de-n'importe-quel-nœud:port` (30000-32767) | `ClusterIP` + un port ouvert sur **chaque** nœud |
| **`LoadBalancer`** | L'extérieur, une adresse dédiée | `NodePort` + un équilibreur de charge externe (cloud, ou ServiceLB dans k3s) |
| `ExternalName` | L'intérieur | Simple alias DNS vers un nom externe (`CNAME`) |

### 6.3.1. ClusterIP et DNS interne

```yaml
# ~/demos/06/svc.yaml
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  selector:
    app: web            # les pods visés
  ports:
    - port: 80          # port du Service
      targetPort: 80    # port des conteneurs (peut différer, ou être un nom de port)
```

```bash
kubectl -n ch6 apply -f ~/demos/06/svc.yaml
kubectl -n ch6 get svc web
```

```
NAME   TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)   AGE
web    ClusterIP   10.43.239.208   <none>        80/TCP    24s
```

L'adresse `10.43.239.208` vient d'une plage **distincte** de celle des pods (`10.43.0.0/16` pour les Services, `10.42.0.0/16` pour les pods, dans k3s). Elle n'appartient à **aucune** interface : c'est une IP **virtuelle**, que **kube-proxy** traduit, sur chaque nœud, vers l'un des pods (règles iptables/nftables).

Un pod client, pour tester de l'intérieur :

```bash
kubectl -n ch6 run client --image=alpine:3.22 -- sleep 3600
kubectl -n ch6 wait --for=condition=Ready pod/client --timeout=60s
kubectl -n ch6 exec client -- cat /etc/resolv.conf
kubectl -n ch6 exec client -- getent hosts web
kubectl -n ch6 exec client -- sh -c 'for i in $(seq 6); do wget -qO- http://web; done'
```

```
search ch6.svc.cluster.local svc.cluster.local cluster.local
nameserver 10.43.0.10
options ndots:5
10.43.239.208     web.ch6.svc.cluster.local  web.ch6.svc.cluster.local web
Bonjour de web-6d8785cbd7-vwglg
Bonjour de web-6d8785cbd7-bk98l
Bonjour de web-6d8785cbd7-vwglg
Bonjour de web-6d8785cbd7-vwglg
Bonjour de web-6d8785cbd7-bk98l
Bonjour de web-6d8785cbd7-bk98l
```

- Le DNS du cluster (**CoreDNS**, Service `kube-dns` en `10.43.0.10`) enregistre chaque Service sous **`<service>.<namespace>.svc.cluster.local`**.
- Les domaines de **recherche** permettent les formes courtes : `web` (même namespace), `web.ch6` (depuis un autre namespace), ou le nom complet.
- La répartition est **aléatoire** (par connexion), pas un tourniquet strict : ici, le troisième pod n'a pas été tiré en 6 requêtes.

| Depuis un pod du namespace… | Nom à utiliser |
|---|---|
| `ch6` | `web` |
| un autre namespace | `web.ch6` (ou `web.ch6.svc.cluster.local`) |

```bash
kubectl create namespace ch6-autre
kubectl -n ch6-autre run c2 --image=alpine:3.22 -- sleep 3600
kubectl -n ch6-autre wait --for=condition=Ready pod/c2 --timeout=60s
kubectl -n ch6-autre exec c2 -- sh -c 'wget -qO- -T2 http://web; wget -qO- -T2 http://web.ch6'
kubectl delete namespace ch6-autre
```

```
wget: bad address 'web'
Bonjour de web-6d8785cbd7-fb9dq
```

> ⚠️ Un Service n'est pas actif **instantanément** partout : le nom résout tout de suite, mais kube-proxy met un court instant à programmer chaque nœud. Une requête lancée dans la seconde qui suit la création peut échouer (`Connection refused`, relevé au TP 3) ; dans un script, prévoyez une nouvelle tentative.

> 💡 Le Service `kubernetes` du namespace `default` (`10.43.0.1:443`) est l'**API server** lui-même : c'est par lui que les pods qui en ont besoin (contrôleurs, outils) joignent l'API.

### 6.3.2. NodePort et LoadBalancer (ServiceLB)

**NodePort** ouvre un même port sur **tous** les nœuds, y compris ceux qui n'hébergent aucun pod du Service :

```bash
kubectl -n ch6 expose deploy web --name=web-np --type=NodePort --port=80
kubectl -n ch6 get svc web-np
for ip in 121 122 123; do curl -s 192.168.56.$ip:32684; done        # le port affiché par la commande précédente
```

```
NAME     TYPE       CLUSTER-IP     EXTERNAL-IP   PORT(S)        AGE
web-np   NodePort   10.43.142.27   <none>        80:32684/TCP   6s
Bonjour de web-6d8785cbd7-z74r7
Bonjour de web-6d8785cbd7-rs4bz
Bonjour de web-6d8785cbd7-z74r7
```

`80:32684/TCP` : port 80 du Service, port **32684** sur les nœuds, attribué au hasard dans 30000-32767 (on peut le fixer avec `nodePort:` dans le manifeste).

**LoadBalancer** demande en plus une **adresse externe**. Dans le cloud, le fournisseur crée un équilibreur de charge. Dans k3s, **ServiceLB** fait le travail avec un pod par nœud (`svclb-*`), qui écoute directement sur le port demandé de chaque nœud :

```bash
kubectl -n ch6 expose deploy web --name=web-lb --type=LoadBalancer --port=8088 --target-port=80
kubectl -n ch6 get svc web-lb
kubectl -n kube-system get pods -l svccontroller.k3s.cattle.io/svcnamespace=ch6 -o wide
curl -s 192.168.56.123:8088
```

```
NAME     TYPE           CLUSTER-IP     EXTERNAL-IP                                    PORT(S)          AGE
web-lb   LoadBalancer   10.43.12.234   192.168.56.121,192.168.56.122,192.168.56.123   8088:32040/TCP   15s
NAME                          READY   STATUS    RESTARTS   AGE   IP           NODE    NOMINATED NODE   READINESS GATES
svclb-web-lb-e07bacfd-97chp   1/1     Running   0          21s   10.42.1.97   node1   <none>           <none>
svclb-web-lb-e07bacfd-j7nqx   1/1     Running   0          21s   10.42.2.84   node2   <none>           <none>
svclb-web-lb-e07bacfd-kxs95   1/1     Running   0          21s   10.42.0.92   cp1     <none>           <none>
Bonjour de web-6d8785cbd7-z74r7
```

> 💡 C'est ainsi que **Traefik** (Service `LoadBalancer` de `kube-system`) occupe les ports 80 et 443 de chaque nœud du labo. Hors cloud, en production, on utilise plutôt **MetalLB** ou **kube-vip**, qui attribuent de vraies adresses IP supplémentaires. Et pour exposer des sites **HTTP**, on préfère un seul point d'entrée, l'**Ingress** (chapitre 8), plutôt qu'un LoadBalancer par application.

### 6.3.3. Endpoints et EndpointSlices

Comment le Service connaît-il ses pods ? Un contrôleur surveille les pods qui correspondent au sélecteur **et sont prêts**, et tient à jour la liste de leurs adresses dans des objets **EndpointSlice** :

```bash
kubectl -n ch6 get endpointslices -l kubernetes.io/service-name=web
kubectl -n ch6 scale deploy web --replicas=1
sleep 5; kubectl -n ch6 get endpointslices -l kubernetes.io/service-name=web
```

```
NAME        ADDRESSTYPE   PORTS   ENDPOINTS                          AGE
web-rsdkw   IPv4          80      10.42.2.62,10.42.1.75,10.42.0.70   23s
deployment.apps/web scaled
NAME        ADDRESSTYPE   PORTS   ENDPOINTS    AGE
web-rsdkw   IPv4          80      10.42.2.62   40s
```

La liste suit les pods **en direct**. kube-proxy, sur chaque nœud, lit ces listes pour programmer ses règles. Un Service **sans** endpoint est le premier réflexe de dépannage quand « le Service ne répond pas » (chapitre 10) :

```bash
kubectl -n ch6 apply -f ~/demos/06/svc-variantes.yaml      # web-faute (selector app=webb) et web-headless
kubectl -n ch6 describe svc web-faute | grep -E 'Selector|Endpoints'
kubectl -n ch6 exec client -- wget -qO- -T3 http://web-faute
```

```
Selector:                 app=webb
Endpoints:                
wget: download timed out
command terminated with exit code 1
```

Le Service existe, a une IP, un nom DNS… mais aucun pod ne porte `app=webb` : rien derrière.

**Service *headless*** (`clusterIP: None`) : pas d'IP virtuelle ni de répartition ; le DNS renvoie **directement les IP des pods**. Utilisé quand le client doit joindre **chaque** pod individuellement (bases de données répliquées, StatefulSets au chapitre 7) :

```bash
kubectl -n ch6 scale deploy web --replicas=3
kubectl -n ch6 exec client -- getent ahostsv4 web-headless | awk '{print $1}' | sort -u
```

```
deployment.apps/web scaled
10.42.0.74
10.42.1.78
10.42.2.62
```

> 📌 **À retenir** : un Service = **un sélecteur** + **des ports**. Le lien vers les pods est **dynamique** : un pod qui naît avec les bons labels (et qui est prêt) est ajouté aux EndpointSlices, un pod qui meurt en est retiré. Les clients, eux, ne voient que le nom et l'IP du Service, qui ne changent jamais.

---

## 6.4. Organisation

### 6.4.1. Namespaces

Les **namespaces** découpent le cluster en espaces logiques : par équipe, par application, par environnement (`dev`, `recette`). À ne pas confondre avec les namespaces du noyau Linux du chapitre 1.

```bash
kubectl get namespaces
```

```
NAME              STATUS   AGE
ch6               Active   3m46s
default           Active   166m
kube-node-lease   Active   166m
kube-public       Active   166m
kube-system       Active   166m
```

| Namespace | Contenu |
|---|---|
| `default` | Les objets créés sans `-n` |
| `kube-system` | Composants et modules du cluster (CoreDNS, Traefik, metrics-server…) |
| `kube-public` | Lisible par tous, même sans authentification (peu utilisé) |
| `kube-node-lease` | Les **baux** des nœuds : chaque kubelet y renouvelle le sien toutes les 10 s, signe de vie (6.5.3) |

Ce qu'un namespace apporte, et ce qu'il n'apporte **pas** :

| Apporte | N'apporte pas (par défaut) |
|---|---|
| Des **noms** indépendants (`web` dans `ch6` et dans `tp6`) | Une **isolation réseau** : un pod joint tous les Services de tous les namespaces (NetworkPolicy, chapitre 9) |
| Une **portée** pour les droits (RBAC, chapitre 9) et les quotas | Une isolation des **nœuds** : les pods de tous les namespaces se partagent les mêmes machines |
| Une **suppression en bloc** (`kubectl delete namespace ch6` supprime tout ce qu'il contient) | — |

Certains objets ne sont dans **aucun** namespace (`kubectl api-resources --namespaced=false`) : Node, Namespace, PersistentVolume, StorageClass, ClusterRole…

> ⚠️ `kubectl delete namespace` est **irréversible** et emporte tout son contenu (y compris les données des volumes, selon leur politique). Vérifiez deux fois le nom… et le contexte.

### 6.4.2. Labels, sélecteurs et annotations

Les **labels** sont des paires `clé: valeur` attachées aux objets, faites pour être **sélectionnées**. Ce sont eux qui relient Deployments, ReplicaSets, pods et Services : il n'y a pas d'autre lien.

| Usage | Exemple |
|---|---|
| Un Deployment / ReplicaSet reconnaît **ses** pods | `selector.matchLabels: {app: web}` |
| Un Service choisit ses pods | `selector: {app: web}` |
| Vous filtrez l'affichage | `kubectl get pods -l app=web` |
| Le scheduler choisit les nœuds | `nodeSelector: {disque: ssd}` (6.5.1) |

**Sélecteurs** en ligne de commande :

| Sélecteur | Sens |
|---|---|
| `-l app=web` | `app` vaut `web` |
| `-l app!=web` | `app` ne vaut pas `web` (y compris les objets **sans** label `app`) |
| `-l 'app in (web,api)'` | `app` vaut `web` ou `api` |
| `-l 'tier notin (db)'` | `tier` ne vaut pas `db` |
| `-l role` / `-l '!role'` | Le label `role` existe / n'existe pas |
| `-l app=web,tier=front` | Les deux conditions (ET) |

```bash
kubectl -n ch6 label pod client role=outil env=formation
kubectl -n ch6 get pods -l 'app in (web,api)' --no-headers | wc -l
kubectl -n ch6 get pods -l 'app!=web'
kubectl -n ch6 get pods -l role -L role,env
```

```
3
NAME     READY   STATUS    RESTARTS   AGE
client   1/1     Running   0          17s
NAME     READY   STATUS    RESTARTS   AGE   ROLE    ENV
client   1/1     Running   0          17s   outil   formation
```

> 💡 Les labels **recommandés** par Kubernetes : `app.kubernetes.io/name`, `app.kubernetes.io/instance`, `app.kubernetes.io/version`, `app.kubernetes.io/component` (`database`, `frontend`), `app.kubernetes.io/part-of` (`boutique`). Les outils (Helm, tableaux de bord) les comprennent. Quelle que soit la convention, fixez-la **dès le début** : le `selector` d'un Deployment ne peut plus être modifié après sa création.

Les **annotations** sont aussi des paires clé-valeur, mais **pas** sélectionnables : elles portent des **informations** (auteur, lien vers la documentation, cause d'un changement) ou des **réglages** destinés à des outils (Traefik, Prometheus, `kubectl` lui-même) :

```bash
kubectl -n ch6 annotate deploy web formation.bstorm.be/responsable="équipe web" kubernetes.io/change-cause="ajout du nom d'hôte"
kubectl -n ch6 get deploy web -o jsonpath='{.metadata.annotations}' | jq 'del(."kubectl.kubernetes.io/last-applied-configuration")'
```

```json
{
  "deployment.kubernetes.io/revision": "2",
  "formation.bstorm.be/responsable": "équipe web",
  "kubernetes.io/change-cause": "ajout du nom d'hôte"
}
```

| | Labels | Annotations |
|---|---|---|
| Sélectionnables | **Oui** | Non |
| Valeur | Courte (63 caractères), restreinte | Libre, longue (JSON, texte) |
| Pour | Grouper, relier, filtrer | Documenter, configurer des outils |

> 💡 `kubectl.kubernetes.io/last-applied-configuration` est l'annotation où `kubectl apply` mémorise le dernier manifeste appliqué, pour calculer ce qu'il faut modifier ou retirer à l'`apply` suivant.

---

## 6.5. Les nœuds

### 6.5.1. Placement des pods

Sans consigne, le **scheduler** répartit les pods sur les nœuds qui ont assez de ressources, en évitant de mettre les répliques d'un même Deployment au même endroit :

```bash
kubectl -n ch6 scale deploy web --replicas=6
kubectl -n ch6 get pods -l app=web -o wide --no-headers | awk '{print $7}' | sort | uniq -c
```

```
      2 cp1
      2 node1
      2 node2
```

Pour **contraindre** le placement, le moyen le plus simple est le **`nodeSelector`**, qui s'appuie sur les **labels des nœuds**. Chaque nœud en porte déjà :

```bash
kubectl get node cp1 -o jsonpath='{.metadata.labels}' | jq
```

```json
{
  "beta.kubernetes.io/arch": "amd64",
  "beta.kubernetes.io/instance-type": "k3s",
  "beta.kubernetes.io/os": "linux",
  "kubernetes.io/arch": "amd64",
  "kubernetes.io/hostname": "cp1",
  "kubernetes.io/os": "linux",
  "node-role.kubernetes.io/control-plane": "true",
  "node.kubernetes.io/instance-type": "k3s"
}
```

`node-role.kubernetes.io/control-plane` donne la colonne `ROLES` de `kubectl get nodes` ; `kubernetes.io/hostname` permet de viser un nœud précis.

On ajoute les siens, puis on les exige dans le modèle de pod :

```bash
kubectl label node node2 disque=ssd
kubectl get nodes -L disque
kubectl -n ch6 apply -f ~/demos/06/rapide.yaml          # nodeSelector: {disque: ssd}
kubectl -n ch6 get pods -l app=rapide -o wide
```

```
node/node2 labeled
NAME    STATUS   ROLES           AGE     VERSION        DISQUE
cp1     Ready    control-plane   3h15m   v1.37.3+k3s1   
node1   Ready    <none>          3h12m   v1.37.3+k3s1   
node2   Ready    <none>          3h10m   v1.37.3+k3s1   ssd
deployment.apps/rapide created
NAME                      READY   STATUS    RESTARTS   AGE   IP           NODE    NOMINATED NODE   READINESS GATES
rapide-664bfc89d9-g9swn   1/1     Running   0          14s   10.42.2.91   node2   <none>           <none>
rapide-664bfc89d9-kg4jf   1/1     Running   0          14s   10.42.2.89   node2   <none>           <none>
rapide-664bfc89d9-mslk8   1/1     Running   0          14s   10.42.2.90   node2   <none>           <none>
```

Si **aucun** nœud ne convient, le pod reste **`Pending`**, et l'événement `FailedScheduling` explique pourquoi :

```bash
kubectl -n ch6 patch deploy rapide -p '{"spec":{"template":{"spec":{"nodeSelector":{"disque":"nvme"}}}}}'
kubectl -n ch6 get pods -l app=rapide
kubectl -n ch6 get events --field-selector reason=FailedScheduling -o custom-columns=OBJET:.involvedObject.name,MESSAGE:.message
```

```
deployment.apps/rapide patched
NAME                      READY   STATUS    RESTARTS   AGE
rapide-664bfc89d9-g9swn   1/1     Running   0          30s
rapide-664bfc89d9-kg4jf   1/1     Running   0          30s
rapide-664bfc89d9-mslk8   1/1     Running   0          30s
rapide-6f8c7b88c9-49pfg   0/1     Pending   0          10s
OBJET                     MESSAGE
rapide-6f8c7b88c9-49pfg   0/3 nodes are available: 3 node(s) didn't match Pod's node affinity/selector. preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
```

Remarquez que les **anciens** pods tournent toujours : le Deployment ne retire l'ancienne version que lorsque la nouvelle est prête (mise à jour progressive, chapitre 8).

| Mécanisme | Effet |
|---|---|
| `nodeSelector` | « Uniquement sur les nœuds qui ont ces labels » |
| *Node affinity* | Même chose, en plus riche : `In`, `NotIn`, préférences pondérées (« de préférence ») |
| *Pod affinity / anti-affinity* | « Près de » / « loin de » d'autres pods (même nœud, même zone) |
| *Topology spread constraints* | Répartir équitablement entre nœuds ou zones |
| *Taints* et *tolerations* | Le nœud **repousse** les pods, sauf ceux qui tolèrent sa marque (nœuds dédiés, plan de contrôle, nœud en panne) |
| `nodeName` | Placer directement sur un nœud, sans scheduler (à éviter) |

```bash
kubectl -n ch6 delete deploy rapide
kubectl label node node2 disque-          # « - » retire le label
```

### 6.5.2. `cordon`, `drain`, `uncordon` : maintenance d'un nœud

Pour intervenir sur un nœud (mise à jour du système, redémarrage, remplacement), on le vide proprement :

| Commande | Effet |
|---|---|
| `kubectl cordon node2` | Le nœud est marqué **non planifiable** (*taint* `node.kubernetes.io/unschedulable`) : aucun **nouveau** pod n'y sera placé ; les pods présents restent |
| `kubectl drain node2 --ignore-daemonsets` | `cordon`, puis **évacuation** des pods : chacun est supprimé et son contrôleur le recrée **ailleurs** |
| `kubectl uncordon node2` | Le nœud redevient planifiable |

```bash
kubectl cordon node2
kubectl get nodes
kubectl -n ch6 scale deploy web --replicas=9
kubectl -n ch6 get pods -l app=web -o wide --no-headers | awk '{print $7}' | sort | uniq -c
```

```
NAME    STATUS                     ROLES           AGE    VERSION
cp1     Ready                      control-plane   166m   v1.37.3+k3s1
node1   Ready                      <none>          163m   v1.37.3+k3s1
node2   Ready,SchedulingDisabled   <none>          161m   v1.37.3+k3s1
      4 cp1
      3 node1
      2 node2
```

Les 3 nouvelles répliques ont évité `node2`, dont les 2 pods sont restés. Le `drain`, lui, refuse de supprimer un pod **sans contrôleur** (il ne serait recréé nulle part) :

```bash
kubectl -n ch6 run solo --image=nginx:1.28-alpine --overrides='{"spec":{"nodeName":"node2"}}'
kubectl drain node2 --ignore-daemonsets
```

```
node/node2 already cordoned
error: unable to drain node "node2" due to error: cannot delete Pods that declare no controller (use --force to override): ch6/solo, continuing command...
There are pending nodes to be drained:
 node2
cannot delete Pods that declare no controller (use --force to override): ch6/solo
```

```bash
kubectl drain node2 --ignore-daemonsets --force
kubectl -n ch6 get pods -l app=web -o wide --no-headers | awk '{print $7}' | sort | uniq -c
```

```
Warning: deleting Pods that declare no controller: ch6/solo; ignoring DaemonSet-managed Pods: kube-system/svclb-traefik-e3144995-wlf6b
evicting pod ch6/web-6d8785cbd7-dxnzw
evicting pod ch6/solo
evicting pod ch6/web-6d8785cbd7-flcwt
pod/web-6d8785cbd7-flcwt evicted
pod/solo evicted
pod/web-6d8785cbd7-dxnzw evicted
node/node2 drained
      5 cp1
      4 node1
```

| Option de `drain` | Pourquoi |
|---|---|
| `--ignore-daemonsets` | Les pods de DaemonSet (un par nœud, ici `svclb-*`) ne peuvent pas aller ailleurs : on les laisse |
| `--force` | Supprimer aussi les pods **sans contrôleur** (perdus définitivement) |
| `--delete-emptydir-data` | Accepter de perdre les volumes `emptyDir` des pods évacués |
| `--timeout`, `--grace-period` | Limiter l'attente |

```bash
kubectl uncordon node2
kubectl -n ch6 get pods -l app=web -o wide --no-headers | awk '{print $7}' | sort | uniq -c
```

```
node/node2 uncordoned
      5 cp1
      4 node1
```

> ⚠️ `uncordon` ne **rééquilibre** rien : les pods déplacés restent où ils sont. `node2` ne recevra que les **prochains** pods créés (mise à l'échelle, mise à jour, remplacement). Pour redistribuer, on relance un déploiement (`kubectl rollout restart deploy web`, chapitre 8).

> 💡 Un `drain` supprime les pods d'**un coup** pour chaque contrôleur. Pour garantir qu'une application garde toujours un minimum de répliques pendant une maintenance, on déclare un **PodDisruptionBudget** (`minAvailable: 2`) : `drain` attend alors que les remplaçants soient prêts avant d'évacuer les suivants.

### 6.5.3. Perte d'un nœud : `NotReady`, *taints* et évacuation

Que se passe-t-il quand un nœud **disparaît** sans prévenir (panne, coupure réseau) ? Simulons-le en arrêtant l'agent k3s de `node2` (le kubelet ne donne plus signe de vie), avec 6 répliques réparties sur les 3 nœuds :

```bash
kubectl -n ch6 create deployment resilient --image=nginx:1.28-alpine --replicas=6
kubectl -n ch6 get pods -l app=resilient -o wide --no-headers | awk '{print $7}' | sort | uniq -c
# sur node2
sudo systemctl stop k3s-agent
```

```
      2 cp1
      2 node1
      2 node2
```

On observe toutes les 30 secondes l'état du nœud, ses *taints*, le nombre de répliques disponibles (`en-service`) et les pods de `node2` (relevé du TP 4, d'où le namespace `tp6`) :

```
arrêt de k3s-agent : 13:42:31
=== 13:42:32 node2=Ready taints= en-service=6
=== 13:43:03 node2=Ready taints= en-service=6
=== 13:43:33 node2=NotReady taints=node.kubernetes.io/unreachable:NoSchedule node.kubernetes.io/unreachable:NoExecute  en-service=4
    resilient-79f9f788c7-8nbt7 Running node2
    resilient-79f9f788c7-mqdjh Running node2
…
=== 13:48:05 node2=NotReady taints=node.kubernetes.io/unreachable:NoSchedule node.kubernetes.io/unreachable:NoExecute  en-service=4
    resilient-79f9f788c7-8nbt7 Running node2
    resilient-79f9f788c7-mqdjh Running node2
=== 13:48:36 node2=NotReady taints=node.kubernetes.io/unreachable:NoSchedule node.kubernetes.io/unreachable:NoExecute  en-service=6
    resilient-79f9f788c7-8nbt7 Terminating node2
    resilient-79f9f788c7-mqdjh Terminating node2
```

```bash
kubectl get node node2 -o jsonpath='{range .spec.taints[*]}{.key}:{.effect} {.timeAdded}{"\n"}{end}'
kubectl -n tp6 get events --field-selector reason=TaintManagerEviction -o custom-columns=HEURE:.lastTimestamp,POD:.involvedObject.name,MESSAGE:.message
```

```
node.kubernetes.io/unreachable:NoSchedule 2026-12-14T13:43:22Z
node.kubernetes.io/unreachable:NoExecute 2026-12-14T13:43:22Z
HEURE                  POD                          MESSAGE
2026-12-14T13:48:23Z   resilient-79f9f788c7-8nbt7   Marking for deletion Pod tp6/resilient-79f9f788c7-8nbt7
2026-12-14T13:48:23Z   resilient-79f9f788c7-mqdjh   Marking for deletion Pod tp6/resilient-79f9f788c7-mqdjh
```

La chronologie :

```
13:42:31  arrêt de l'agent : le kubelet ne renouvelle plus son bail (kube-node-lease)
   │      ~40 s sans nouvelles (node-monitor-grace-period) + délai de détection
13:43:22  node2 → NotReady (conditions « Unknown »), taints unreachable:NoSchedule et :NoExecute
   │      les pods de node2 ne sont plus « prêts » : retirés des Services, Deployment à 4/6
   │      mais ils TOLÈRENT unreachable pendant 300 s : personne ne les remplace
13:48:23  fin de la tolérance (13:43:22 + 300 s) : éviction, pods Terminating,
   │      remplaçants créés sur cp1 et node1 → 6/6
   │      les anciens restent Terminating : leur kubelet ne peut pas confirmer l'arrêt
13:50:11  retour de l'agent : le kubelet arrête les anciens conteneurs, les pods disparaissent
```

D'où viennent ces 300 s ? Chaque pod reçoit **automatiquement** deux tolérances à sa création :

```bash
kubectl -n ch6 get pod -l app=resilient -o jsonpath='{.items[0].spec.tolerations}' | jq -c '.[]'
```

```
{"effect":"NoExecute","key":"node.kubernetes.io/not-ready","operator":"Exists","tolerationSeconds":300}
{"effect":"NoExecute","key":"node.kubernetes.io/unreachable","operator":"Exists","tolerationSeconds":300}
```

Kubernetes ne sait pas distinguer un nœud **mort** d'une **coupure réseau** passagère : il attend 5 minutes avant de déclarer les pods perdus, pour ne pas tout déplacer au moindre incident. On peut réduire ce délai pour une application critique, en déclarant ses propres `tolerations` avec un `tolerationSeconds` plus court (`~/demos/06/resilient.yaml` utilise 30 s pour la démonstration).

| Moment | Nœud | Pods du nœud | Application |
|---|---|---|---|
| 0 | Arrêt (panne, coupure) | Tournent peut-être encore | Normale |
| ~40-50 s | `NotReady`, *taints* `unreachable` | Retirés des Services (plus « prêts ») | **Capacité réduite** |
| + 300 s | — | Évincés (`Terminating`), recréés ailleurs | Capacité rétablie |
| Retour du nœud | `Ready` | Anciens pods nettoyés | Normale ; le nœud est vide (pas de rééquilibrage) |

> ⚠️ Un pod **sans contrôleur** sur le nœud perdu est évincé lui aussi… et **jamais recréé**. C'est arrivé au pod `solo` du TP 4.

> 📌 **À retenir** : la haute disponibilité suppose **plusieurs répliques sur plusieurs nœuds**. Pendant les 5 minutes de tolérance, seules les répliques des **autres** nœuds servent : une application à une seule réplique, placée sur le nœud perdu, est indisponible tout ce temps.

---

## Résumé

| Notion | À retenir |
|---|---|
| Pod | Un ou plusieurs conteneurs, même nœud, même IP, `localhost` ; init containers et sidecars |
| Manifeste | `apiVersion`, `kind`, `metadata` (nom, labels), `spec` ; `kubectl apply -f` (déclaratif) |
| Phases | `Pending`, `Running`, `Succeeded`, `Failed`, `Unknown` ; `STATUS` plus détaillé |
| `restartPolicy` | `Always` / `OnFailure` / `Never`, appliquée par le **kubelet** ; *back-off* → `CrashLoopBackOff` |
| Pod seul | Jamais recréé : toujours passer par un contrôleur |
| Deployment → ReplicaSet → Pods | Le ReplicaSet maintient N pods **selon le sélecteur** ; le Deployment gère les versions |
| Mise à l'échelle | `scale` (impératif) ou `replicas:` + `apply` (déclaratif) : une seule source de vérité |
| Service | Sélecteur + ports → IP virtuelle et nom DNS **stables**, répartition de charge |
| DNS | `<service>.<namespace>.svc.cluster.local` ; `web` dans le namespace, `web.ns` ailleurs |
| Types | `ClusterIP` (interne), `NodePort` (port 30000-32767 sur chaque nœud), `LoadBalancer` (ServiceLB dans k3s) |
| EndpointSlices | Les IP des pods prêts derrière un Service ; vides = sélecteur faux ou pods pas prêts |
| Headless | `clusterIP: None` : le DNS renvoie les IP des pods |
| Namespaces | Noms, droits, quotas, suppression en bloc ; **pas** d'isolation réseau par défaut |
| Labels / annotations | Sélectionnables, pour relier / informatives, pour documenter et configurer |
| Placement | Répartition automatique ; `nodeSelector` sur les labels des nœuds ; `Pending` si impossible |
| Maintenance | `cordon` → `drain --ignore-daemonsets` → intervention → `uncordon` (pas de rééquilibrage) |
| Perte d'un nœud | `NotReady` après 40 à 50 s, pods retirés des Services, puis évincés et recréés ailleurs après **5 min** (tolérance par défaut) |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Pod** | Plus petite unité déployable : un ou plusieurs conteneurs partageant réseau et volumes |
| ***Init container*** | Conteneur exécuté jusqu'au bout avant les conteneurs principaux du pod |
| ***Sidecar*** | Conteneur auxiliaire qui accompagne le conteneur principal dans le pod |
| **Phase** | État global d'un pod : `Pending`, `Running`, `Succeeded`, `Failed`, `Unknown` |
| **`restartPolicy`** | Politique de redémarrage des conteneurs d'un pod, appliquée par le kubelet |
| **`CrashLoopBackOff`** | Conteneur qui s'arrête en boucle ; le kubelet espace les redémarrages |
| **Deployment** | Contrôleur qui gère des pods identiques et leurs versions, via des ReplicaSets |
| **ReplicaSet** | Contrôleur qui maintient un nombre donné de pods correspondant à un sélecteur |
| **Service** | Point d'accès stable (IP virtuelle, nom DNS) vers un ensemble de pods |
| **ClusterIP / NodePort / LoadBalancer** | Service interne / ouvert sur un port de chaque nœud / avec adresse externe |
| **ServiceLB** | Équilibreur de charge intégré à k3s pour les Services `LoadBalancer` |
| **EndpointSlice** | Liste des adresses des pods prêts derrière un Service |
| **Service *headless*** | Service sans IP virtuelle, dont le nom DNS renvoie les IP des pods |
| **Namespace** | Espace de noms logique du cluster |
| **Label** | Étiquette clé-valeur sélectionnable |
| **Sélecteur** | Condition sur les labels, qui désigne un ensemble d'objets |
| **Annotation** | Métadonnée clé-valeur non sélectionnable |
| **`nodeSelector`** | Contrainte de placement sur les labels des nœuds |
| ***Taint* / *toleration*** | Marque qui repousse les pods d'un nœud / autorisation d'un pod à l'ignorer |
| **`cordon` / `drain` / `uncordon`** | Rendre un nœud non planifiable / l'évacuer / le remettre en service |
| **Éviction** | Suppression d'un pod par Kubernetes pour libérer un nœud |

---

## Travaux pratiques

> Sur **`cp1`**, en tant que `vagrant`, dans le namespace **`tp6`** (`kubectl create namespace tp6`, puis `kubectl config set-context --current --namespace=tp6`). Solutions : [Exercices/06_ObjetsFondamentaux.md](Exercices/06_ObjetsFondamentaux.md).

### TP 1 — Le même YAML des deux côtés

Au chapitre 4 (TP 1), vous avez généré avec `podman kube generate -s` le manifeste `~/tp4/livre-dor.yaml` : un pod et un Service. (Si vous ne l'avez plus, une copie est dans `~/demos/06/livre-dor.yaml`.)

1. Appliquez-le **tel quel** sur le cluster avec `kubectl apply -f`. Sur quel nœud tourne le pod ? Joignez l'application par son Service depuis l'extérieur.
2. Quels champs du manifeste sont propres à Podman, ou inutiles pour Kubernetes ? Que deviennent-ils ?
3. Supprimez le pod. Est-il recréé ? Transformez le manifeste en **Deployment** à 2 répliques (gardez le Service), appliquez-le et vérifiez que le Service répartit les requêtes.

### TP 2 — Premier Deployment

1. Écrivez `~/tp6/web.yaml` : un Deployment `web` de 3 répliques de `nginx:1.28-alpine`, labels `app: web` et `tier: front`. Appliquez-le.
2. Retrouvez la chaîne Deployment → ReplicaSet → Pods : noms, labels, `ownerReferences`.
3. Supprimez un pod, puis retirez le label `app` d'un autre. Combien de pods `web` tournent ensuite ? Combien de pods au total dans le namespace ? Expliquez.
4. Passez à 6 répliques avec `kubectl scale`, puis réappliquez `web.yaml`. Combien de pods ? Pourquoi ?
5. Écrivez un pod `cassé` qui exécute `sh -c "exit 3"` avec la politique de redémarrage par défaut. Observez `STATUS` et `RESTARTS` pendant une minute. Changez la politique en `OnFailure`, puis `Never` (il faut supprimer et recréer le pod : pourquoi ?).

### TP 3 — Services et labels

1. Exposez `web` avec un Service `ClusterIP` (manifeste `~/tp6/web-svc.yaml`). Depuis un pod `client` (`alpine:3.22`), joignez-le par `web`, puis par son nom complet.
2. Depuis le namespace `default`, quel nom faut-il utiliser ?
3. Affichez les EndpointSlices du Service. Passez à 1 réplique : que deviennent-ils ?
4. Créez un second Deployment `web-v2` (`nginx:1.29-alpine`, labels `app: web`, `tier: front`, `version: v2`). Que contiennent maintenant les EndpointSlices de `web` ? Comment faire pour que le Service n'envoie le trafic **qu'à** la v2 ? Et pour faire un « 50/50 » ?
5. Exposez `web` en `NodePort` sur le port **30606** et testez-le sur les 3 nœuds. Puis en `LoadBalancer` sur le port **8089** : quels pods apparaissent dans `kube-system` ?

### TP 4 — Perdre un nœud

1. Créez un Deployment `resilient` de 6 répliques. Notez la répartition.
2. Mettez `node2` en maintenance proprement (`drain`). Où vont ses pods ? Remettez-le en service : les pods reviennent-ils ? Comment rééquilibrer ?
3. Placez d'abord un pod **seul** sur `node2` : `kubectl run solo --image=nginx:1.28-alpine --overrides='{"spec":{"nodeName":"node2"}}'`. Simulez maintenant une **panne** : `sudo systemctl stop k3s-agent` sur `node2`. Relevez, minute par minute : l'état du nœud, ses *taints*, l'état des pods qui y tournaient, le nombre de pods `resilient` en service. Combien de temps faut-il avant que les pods soient recréés ailleurs ? D'où vient ce délai ?
4. Redémarrez l'agent (`sudo systemctl start k3s-agent`). Que deviennent les anciens pods de `node2` ?
5. Que devient le pod `solo` ?

> ⚠️ Le TP dure une dizaine de minutes. Redémarrez toujours l'agent de `node2` à la fin, et vérifiez `kubectl get nodes`.

### Exercice d'application

> **[Boutique, saison 3](exercices/06_ObjetsFondamentaux/boutique/README.md)** : premier déploiement de l'application 3 tiers sur le cluster : un Deployment et un Service par tier, répliques, DNS interne, NodePort, et ce que Kubernetes résout (ou pas encore) par rapport à Podman. Corrigé : [exercices/solutions/06_ObjetsFondamentaux/boutique/](exercices/solutions/06_ObjetsFondamentaux/boutique/README.md).

---

➡️ **Chapitre suivant** : [7. Configuration et stockage](07_ConfigurationEtStockage.md)
