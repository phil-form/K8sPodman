# Chapitre 11 — De Docker à Kubernetes, et au-delà

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - traduire un fichier **Compose** en manifestes Kubernetes avec **Kompose**, et dresser la liste de ce qu'il faut **revoir** avant la production ;
> - situer `podman kube generate` par rapport à Kompose ;
> - installer, configurer, mettre à jour et revenir en arrière sur une application empaquetée avec **Helm** (*chart*, *values*, *release*) ;
> - décliner une application en plusieurs environnements avec **Kustomize** (*base*, *overlays*, `kubectl apply -k`) ;
> - expliquer ce qu'est une **CustomResourceDefinition** (CRD) et un **opérateur** ;
> - confier une base PostgreSQL à l'opérateur **CloudNativePG**, et comparer le résultat au StatefulSet du chapitre 7.

> 💡 Prérequis : chapitres 5 à 10. Ce chapitre reprend et prolonge la section 15.5 de la formation Docker avancée (« De Docker à Kubernetes »). Les commandes se lancent sur **`cp1`**, dans le namespace `ch11` (ou `ch11-recette` / `ch11-production` pour Kustomize). Les fichiers des exemples sont dans `~/demos/11/`.

---

## Sommaire

- [Trois besoins après les premiers manifestes](#trois-besoins-après-les-premiers-manifestes)
- [11.1. Migrer](#111-migrer)
  - [11.1.1. Du `compose.yaml` aux objets Kubernetes : Kompose et ce qu'il faut revoir](#1111-du-composeyaml-aux-objets-kubernetes--kompose-et-ce-quil-faut-revoir)
  - [11.1.2. `podman kube generate`](#1112-podman-kube-generate)
- [11.2. Empaqueter](#112-empaqueter)
  - [11.2.1. Helm : charts, *values*, *releases*](#1121-helm--charts-values-releases)
  - [11.2.2. Kustomize : base et *overlays*](#1122-kustomize--base-et-overlays)
- [11.3. Étendre Kubernetes](#113-étendre-kubernetes)
  - [11.3.1. CustomResourceDefinitions : de nouveaux types d'objets](#1131-customresourcedefinitions--de-nouveaux-types-dobjets)
  - [11.3.2. Opérateurs : PostgreSQL avec CloudNativePG](#1132-opérateurs--postgresql-avec-cloudnativepg)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Trois besoins après les premiers manifestes

Aux chapitres 6 à 10, vous avez écrit vos manifestes **à la main**, pour **un** environnement, avec les objets **standards** de Kubernetes. Dans la vraie vie, trois besoins apparaissent vite :

```
  ┌─────────────────────┐      ┌──────────────────────────┐      ┌──────────────────────────────┐
  │ 11.1  MIGRER        │      │ 11.2  EMPAQUETER         │      │ 11.3  ÉTENDRE                │
  │                     │      │                          │      │                              │
  │ compose.yaml        │      │ une application,         │      │ des objets que Kubernetes    │
  │ conteneurs Podman   │ ───► │ plusieurs environnements │ ───► │ ne connaît pas :             │
  │       │             │      │ (recette, production)    │      │ « une base PostgreSQL        │
  │       ▼             │      │ et plusieurs versions    │      │   à 3 instances »            │
  │ manifestes YAML     │      │                          │      │                              │
  │                     │      │ Helm      : modèles      │      │ CRD       : le nouveau type  │
  │ Kompose             │      │ Kustomize : base + patch │      │ opérateur : le savoir-faire  │
  │ podman kube generate│      │                          │      │ (CloudNativePG)              │
  └─────────────────────┘      └──────────────────────────┘      └──────────────────────────────┘
```

Ce chapitre est un **tour d'horizon** : chacun de ces outils mériterait une formation à lui seul. L'objectif est de savoir **à quoi ils servent**, de les **utiliser** dans les cas simples, et de savoir **ce qu'ils ne font pas**.

---

## 11.1. Migrer

### 11.1.1. Du `compose.yaml` aux objets Kubernetes : Kompose et ce qu'il faut revoir

Vous connaissez déjà la plupart des notions de Kubernetes sous leur nom Compose. Le passage est d'abord un changement de **vocabulaire** :

| Besoin | Docker Compose / Podman | Kubernetes | Chapitre |
|---|---|---|---|
| Unité d'exécution | Conteneur | **Pod** | 6 |
| Répliques sans état | `deploy.replicas` | **Deployment** (+ ReplicaSet) | 6 |
| Nom DNS stable entre services | Nom du service (réseau du projet) | **Service** (ClusterIP) | 6 |
| Exposer à l'extérieur | `ports:` | **Ingress** (ou NodePort) | 6, 8 |
| Configuration | `environment:`, fichiers | **ConfigMap** | 7 |
| Mots de passe | `environment:`, `secrets:` | **Secret** | 7 |
| Volume persistant | Volume nommé | **PVC** / PV / StorageClass | 7 |
| Base de données | Un service avec un volume | **StatefulSet** (+ Service *headless*) | 7 |
| Santé | `healthcheck:` | Sondes *startup*, *readiness*, *liveness* | 8 |
| Ressources | `deploy.resources` | `requests` / `limits` | 8 |
| Ordre de démarrage | `depends_on` | **Aucun** : l'application doit réessayer | 6 |
| Cloisonnement | Projet Compose | **Namespace** | 6 |

**Kompose** fait cette traduction automatiquement. Prenons le `compose.yaml` de l'API de la boutique et de sa base (`~/demos/11/compose.yaml`) :

```yaml
services:
  db:
    image: docker.io/library/postgres:17-alpine
    environment:
      POSTGRES_DB: app
      POSTGRES_USER: app
      POSTGRES_PASSWORD: "1234"
    volumes:
      - db-data:/var/lib/postgresql/data
  api:
    image: cp1:5000/backend:1.0
    environment:
      DB_HOST: db
      DB_NAME: app
      DB_USER: app
      DB_PASSWORD: "1234"
    ports:
      - "3000:3000"
    depends_on:
      - db
volumes:
  db-data:
```

Ce fichier fonctionne avec `podman compose up` (chapitre 3). Traduisons-le :

```bash
cd ~/demos/11
kompose convert -f compose.yaml -o brut/      # un fichier par objet, dans le dossier brut/
```

```
WARN Service "db" won't be created because 'ports' is not specified 
WARN File don't exist or failed to check if the directory is empty: stat :/var/lib/postgresql/data: no such file or directory 
INFO Kubernetes file "brut/api-service.yaml" created 
INFO Kubernetes file "brut/api-deployment.yaml" created 
INFO Kubernetes file "brut/db-deployment.yaml" created 
INFO Kubernetes file "brut/db-data-persistentvolumeclaim.yaml" created 
```

| Dans `compose.yaml` | Produit par Kompose |
|---|---|
| Service `api` (avec `ports:`) | Deployment `api` + Service `api` (ClusterIP, port 3000) |
| Service `db` (sans `ports:`) | Deployment `db`, **sans Service** (premier avertissement) |
| Volume nommé `db-data` | PVC `db-data` de **100 Mi**, classe par défaut |
| `environment:` | `env:` en clair, mots de passe compris |
| `depends_on` | Rien |

Le premier avertissement est le plus important. Appliquons tout de même :

```bash
kubectl create namespace ch11
kubectl -n ch11 apply -f brut/
sleep 60; kubectl -n ch11 get pods,svc,pvc
kubectl -n ch11 logs deploy/api | grep -E "code|hostname"
```

```
NAME                      READY   STATUS      RESTARTS      AGE
pod/api-886d4dc5b-ch2vl   0/1     Completed   3 (46s ago)   66s
pod/db-5b85896ff6-tckf8   1/1     Running     0             66s

NAME          TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)    AGE
service/api   ClusterIP   10.43.217.196   <none>        3000/TCP   66s

NAME                            STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/db-data   Bound    pvc-45f40d9e-8d27-4ceb-b3f8-e659be5f1fb0   100Mi      RWO            local-path     <unset>                 66s
  code: 'ENOTFOUND',
  hostname: 'db'
```

Tout est « créé », rien ne fonctionne : l'API ne trouve pas le nom `db`. Avec Compose, **chaque** service est joignable par son nom sur le réseau du projet ; dans Kubernetes, un nom DNS n'existe que s'il y a un **Service**, et Kompose n'en crée que pour les services qui déclarent un port. L'API s'arrête alors proprement (code 0, `Completed`), et Kubernetes la relance en boucle : c'est la panne « sortie 0 » du chapitre 10.

**Guider Kompose.** On peut corriger le fichier Compose sans le casser pour Compose : la clé `expose` (port interne) et des **labels** `kompose.*` que Compose ignore (`~/demos/11/compose-revu.yaml`) :

```yaml
services:
  db:
    # …
    expose:
      - "5432"                                  # sans port déclaré, Kompose ne crée pas de Service
    labels:
      kompose.controller.type: statefulset      # une base : StatefulSet plutôt que Deployment
      kompose.volume.size: 1Gi                  # taille du volume (100Mi par défaut)
  api:
    # …
    labels:
      kompose.service.expose: api.192.168.56.121.nip.io   # un Ingress sur ce nom
      kompose.service.expose.ingress-class-name: traefik
```

```bash
kompose convert -f compose-revu.yaml -o revu/ --with-kompose-annotation=false
ls revu/
```

```
api-deployment.yaml
api-ingress.yaml
api-service.yaml
db-service.yaml
db-statefulset.yaml
```

| Label (ou option) | Effet |
|---|---|
| `kompose.controller.type: statefulset` (`deployment`, `daemonset`) | Type de contrôleur ; en StatefulSet, le volume devient un `volumeClaimTemplates` |
| `kompose.volume.size: 1Gi` | Taille du PVC |
| `kompose.service.type: nodeport` (`loadbalancer`, `headless`) | Type du Service |
| `kompose.service.expose: <nom d'hôte>` | Crée un **Ingress** sur ce nom |
| `kompose.service.expose.ingress-class-name: traefik` | Classe de l'Ingress |
| `--with-kompose-annotation=false` | Retire les annotations `kompose.cmd` / `kompose.version` des objets |
| `-o fichier.yaml` ou `-o dossier/` | Un seul fichier, ou un fichier par objet dans un dossier |

```bash
kubectl -n ch11 apply -f revu/
kubectl -n ch11 rollout status deploy/api
sleep 5; curl -s -w ' [%{http_code}]\n' http://api.192.168.56.121.nip.io/items
```

```
deployment "api" successfully rolled out
Bad Gateway [502]
```

Le déploiement est « réussi » en une seconde… et Traefik répond **502** : sans sonde *readiness*, le pod est déclaré prêt dès que le processus démarre, alors que l'API compile encore son code (chapitre 8). Une minute plus tard, `/items` répond `[]`. Mais le manifeste n'a toujours ni sonde, ni limite, ni `securityContext`, ni Secret :

```bash
grep -E 'Probe|limits|securityContext|secretKeyRef' revu/*.yaml || echo "ni sonde, ni limite, ni securityContext, ni Secret"
```

```
ni sonde, ni limite, ni securityContext, ni Secret
```

**Ce qu'il faut revoir** après Kompose (et après `podman kube generate`) :

| À revoir | Pourquoi | Chapitre |
|---|---|---|
| **Services** des dépendances | Pas de port déclaré → pas de Service → pas de nom DNS | 6 |
| **Mots de passe** en clair dans `env:` | À déplacer dans un **Secret** (`secretKeyRef`, fichier `_FILE`), hors du dépôt Git | 7 |
| Base de données en **Deployment** | StatefulSet + Service *headless*, `volumeClaimTemplates` ; ou un **opérateur** (11.3.2) | 7 |
| Taille et classe des **volumes** | 100 Mi par défaut, classe par défaut du cluster | 7 |
| **Sondes** | `healthcheck:` n'est pas toujours traduit ; sans *readiness*, du trafic part vers un pod pas prêt | 8 |
| **Ressources** | Ni `requests` ni `limits` : QoS *BestEffort*, premier pod évincé | 8 |
| **Exposition** | `ports:` → Service ClusterIP seulement ; un **Ingress** est à écrire (ou `kompose.service.expose`) | 8 |
| **Ordre de démarrage** | `depends_on` ignoré : l'application doit réessayer, ou une sonde la protège | 6, 8 |
| **Sécurité** | Ni `securityContext`, ni ServiceAccount dédié, ni NetworkPolicy | 9 |
| **Images** | Étiquette précise, registre joignable par les **nœuds** | 10 |

> 📌 **À retenir** : Kompose fait le **gros œuvre** : un objet par service, au bon format. Il produit un **point de départ**, jamais un manifeste de production. Comptez le temps de relecture : c'est là que se trouve l'essentiel du travail de migration.

> 💡 Kompose n'est pas indispensable. Pour une application de deux ou trois services, écrire les manifestes à la main en partant d'un modèle (`kubectl create deployment … --dry-run=client -o yaml`, chapitre 6) prend à peine plus de temps, et oblige à se poser les bonnes questions.

### 11.1.2. `podman kube generate`

Au chapitre 4, `podman kube generate` exportait un **pod** Podman en YAML Kubernetes. Appliqué au même projet Compose, lancé avec `podman-compose` (qui regroupe les conteneurs d'un projet dans un pod, chapitre 3) :

```bash
cd ~/demos/11
podman-compose up -d
podman kube generate pod_11 --type deployment -s -f genere.yaml
grep -nE 'NOTE|^kind:|^  name:|- name: 11|value: db$|claimName|nodePort' genere.yaml
```

Extrait du fichier produit :

```yaml
# NOTE: The namespace sharing for a pod has been modified by the user and is not the same as the
# default settings for kubernetes. This can lead to unexpected behavior when running the generated
# kube yaml in a kubernetes cluster.
---
apiVersion: v1
kind: Service
metadata:
  name: pod11
spec:
  ports:
  - name: "3000"
    nodePort: 31523
    port: 3000
    targetPort: 3000
  type: NodePort
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: pod11-deployment
spec:
  template:
    spec:
      containers:
      - args:
        - postgres
        # …
        image: docker.io/library/postgres:17-alpine
        name: 11db1
      - env:
        # …
        - name: DB_HOST
          value: db
        image: cp1:5000/backend:1.0
        name: 11api1
      volumes:
      - name: 11-db-data-pvc
        persistentVolumeClaim:
          claimName: 11-db-data
```

La différence avec Kompose est une question de **granularité** :

| | Kompose | `podman kube generate` |
|---|---|---|
| Point de départ | Un **fichier** `compose.yaml` | Des conteneurs ou un pod qui **tournent** |
| Découpage | **Un Deployment par service** : chaque tier se met à l'échelle, se met à jour et redémarre seul | **Un seul pod** pour tout le projet : la base et l'API vivent et meurent ensemble, une seule réplique possible |
| Communication | Par des **Services** (noms DNS) | Par `localhost` dans le pod… mais `DB_HOST: db` a été recopié tel quel, et ne résout plus |
| Volumes | PVC créés | PVC **référencés** (`claimName`), à créer |
| Secrets, santé | Variables en clair ; sondes partielles | Secrets et contrôles de santé **perdus** (chapitre 4) |
| Usage typique | Migrer un projet Compose vers un cluster | Passer d'un essai sur un poste à un premier YAML ; Quadlet `.kube` |

> ⚠️ Un pod qui contient **toute** l'application est l'erreur de conception la plus fréquente après une migration : un pod, c'est **un** composant et ses éventuels conteneurs auxiliaires (*sidecars*). Ici, il faut séparer la base et l'API en deux objets, et créer un Service `db`.

> 💡 L'outil compte moins que la **relecture** : quelle que soit la source (Kompose, Podman, un modèle trouvé en ligne), on repasse le manifeste au crible du tableau de la section précédente.

---

## 11.2. Empaqueter

La boutique tourne en **recette** (pour tester) et en **production**. Les deux environnements utilisent les mêmes images et presque les mêmes manifestes : seuls changent le namespace, le nom d'hôte de l'Ingress, le nombre de répliques, une annonce… Copier les fichiers dans deux dossiers fonctionne une semaine, puis les copies divergent. Deux approches s'imposent :

```
  Helm : des MODÈLES + des VALEURS                 Kustomize : une BASE + des PATCHS
  ─────────────────────────────────                 ──────────────────────────────────
  templates/deployment.yaml                         base/deployment.yaml   (YAML valide, sans trou)
    replicas: {{ .Values.replicaCount }}                     │
          │                                         overlays/recette/      overlays/production/
  values.yaml           replicaCount: 1               namespace: …-recette   namespace: …-production
  valeurs-prod.yaml     replicaCount: 3               replicas: 1            replicas: 3
          │                                                  │                      │
          ▼                                                  ▼                      ▼
  helm install / upgrade                            kubectl apply -k        kubectl apply -k
  (Helm garde un historique : release)              (pas d'historique, pas de dépendance)
```

### 11.2.1. Helm : charts, *values*, *releases*

**Helm** est le gestionnaire de paquets de Kubernetes, comme `apt` pour Debian. Il s'installe sur le poste d'administration (un seul binaire, `helm` ; déjà présent sur `cp1`) et parle à l'API server avec le même `~/.kube/config` que `kubectl`.

| Terme | Définition |
|---|---|
| **Chart** | Le paquet : des **modèles** (*templates*) de manifestes, un fichier `values.yaml` de valeurs par défaut, des métadonnées (`Chart.yaml`) |
| **Values** | Les paramètres d'installation : `values.yaml` du chart, surchargé par vos fichiers (`-f`) et options (`--set`) |
| **Release** | **Une installation** d'un chart dans un namespace, sous un nom ; le même chart peut être installé plusieurs fois |
| **Révision** | Chaque `install`, `upgrade` ou `rollback` crée une révision numérotée de la release |
| **Dépôt** (*repository*) | Où l'on trouve les charts : dépôt HTTP (`helm repo add`) ou registre **OCI** (comme les images) |

Un chart est une arborescence (ici, le chart du serveur de démonstration *podinfo*, `~/demos/11/helm/podinfo-7.0.0.tgz`) :

```
podinfo/
├── Chart.yaml              # nom, version du chart (7.0.0), version de l'application (appVersion)
├── values.yaml             # valeurs par défaut : replicaCount, image, ui, ingress, resources…
├── values.schema.json      # (facultatif) schéma de validation des valeurs
└── templates/              # modèles Go : du YAML avec des trous {{ … }}
    ├── _helpers.tpl
    ├── deployment.yaml
    ├── service.yaml
    ├── ingress.yaml
    └── …
```

Dans `templates/deployment.yaml`, les valeurs remplissent les trous :

```yaml
  name: {{ template "podinfo.fullname" . }}
  replicas: {{ .Values.replicaCount }}
          {{- if .Values.ui.message }}
          - name: PODINFO_UI_MESSAGE
            value: {{ quote .Values.ui.message }}
```

**Installer.** On ne modifie **jamais** le `values.yaml` du chart : on écrit un fichier avec **seulement ce qui diffère** (`~/demos/11/helm/valeurs.yaml`) :

```yaml
replicaCount: 2
ui:
  message: "Bonjour depuis Helm"
  color: "#17694f"
ingress:
  enabled: true
  className: traefik
  hosts:
    - host: podinfo.192.168.56.121.nip.io
      paths:
        - path: /
          pathType: Prefix
```

```bash
cd ~/demos/11
helm show values helm/podinfo-7.0.0.tgz | less     # toutes les valeurs possibles, commentées
helm install vitrine helm/podinfo-7.0.0.tgz -n ch11 --create-namespace -f helm/valeurs.yaml --wait
helm list -n ch11
kubectl -n ch11 get deploy,svc,ing,secret
```

```
NAME: vitrine
LAST DEPLOYED: Mon Dec 14 14:47:31 2026
NAMESPACE: ch11
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
NOTES:
1. Get the application URL by running these commands:
  http://podinfo.192.168.56.121.nip.io/
NAME   	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART        	APP VERSION
vitrine	ch11     	1       	2026-12-14 14:47:31.268650611 +0000 UTC	deployed	podinfo-7.0.0	7.0.0      
NAME                              READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/vitrine-podinfo   2/2     2            2           6s

NAME                      TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)             AGE
service/vitrine-podinfo   ClusterIP   10.43.134.103   <none>        9898/TCP,9999/TCP   6s

NAME                                        CLASS     HOSTS                           ADDRESS                                        PORTS   AGE
ingress.networking.k8s.io/vitrine-podinfo   traefik   podinfo.192.168.56.121.nip.io   192.168.56.121,192.168.56.122,192.168.56.123   80      6s

NAME                                   TYPE                 DATA   AGE
secret/sh.helm.release.v1.vitrine.v1   helm.sh/release.v1   1      6s
```

Les objets portent le nom de la release (`vitrine-podinfo`) : on peut installer le chart une seconde fois sous un autre nom sans conflit. Helm conserve l'état de chaque révision dans un **Secret** `sh.helm.release.v1.<release>.v<n>` du namespace : pas de base de données côté Helm, tout est dans le cluster.

```bash
curl -s http://podinfo.192.168.56.121.nip.io/ | grep -E 'hostname|message'
```

```
  "hostname": "vitrine-podinfo-6b748d7568-f5lhm",
  "message": "Bonjour depuis Helm",
```

**Mettre à jour, revenir en arrière.**

```bash
helm upgrade vitrine helm/podinfo-7.0.0.tgz -n ch11 -f helm/valeurs.yaml \
  --set ui.message="Version 2" --set replicaCount=3 --wait
helm history vitrine -n ch11
helm get values vitrine -n ch11          # les valeurs fournies pour la révision en cours
```

```
REVISION	UPDATED                 	STATUS    	CHART        	APP VERSION	DESCRIPTION     
1       	Mon Dec 14 14:47:31 2026	superseded	podinfo-7.0.0	7.0.0      	Install complete
2       	Mon Dec 14 14:47:42 2026	deployed  	podinfo-7.0.0	7.0.0      	Upgrade complete
USER-SUPPLIED VALUES:
ingress:
  className: traefik
  enabled: true
  hosts:
  - host: podinfo.192.168.56.121.nip.io
    paths:
    - path: /
      pathType: Prefix
replicaCount: 3
ui:
  color: '#17694f'
  message: Version 2
```

```bash
helm rollback vitrine 1 -n ch11 --wait
helm history vitrine -n ch11
```

```
Rollback was a success! Happy Helming!
REVISION	UPDATED                 	STATUS    	CHART        	APP VERSION	DESCRIPTION     
1       	Mon Dec 14 14:47:31 2026	superseded	podinfo-7.0.0	7.0.0      	Install complete
2       	Mon Dec 14 14:47:42 2026	superseded	podinfo-7.0.0	7.0.0      	Upgrade complete
3       	Mon Dec 14 14:47:48 2026	deployed  	podinfo-7.0.0	7.0.0      	Rollback to 1   
```

Un *rollback* ne revient pas en arrière dans l'historique : il crée une **nouvelle** révision (3) identique à la 1. Contrairement à `kubectl rollout undo` (chapitre 8), il restaure **tous** les objets du chart (Deployment, Service, Ingress, ConfigMap…), pas seulement le modèle de pod d'un Deployment.

| Commande | Rôle |
|---|---|
| `helm repo add <nom> <url>`, `helm repo update`, `helm search repo <mot>` | Déclarer un dépôt HTTP, rafraîchir, chercher un chart |
| `helm show chart\|values\|readme <chart>` | Lire un chart **avant** de l'installer |
| `helm install <release> <chart> -n <ns> -f valeurs.yaml [--set clé=valeur] [--version x.y.z]` | Installer |
| `helm upgrade --install …` | Installer ou mettre à jour (idempotent : idéal en intégration continue) |
| `helm list [-A]`, `helm status <release>` | Releases installées, état |
| `helm get values\|manifest <release>` | Valeurs fournies, manifestes effectivement appliqués |
| `helm history <release>`, `helm rollback <release> <révision>` | Historique, retour à une révision |
| `helm template <release> <chart> -f valeurs.yaml` | **Produire** les manifestes sans rien installer (relecture, `kubectl diff`) |
| `helm uninstall <release> -n <ns>` | Supprimer la release et ses objets |
| `helm create <nom>` | Squelette d'un chart à vous |

**Ordre de priorité des valeurs**, de la plus faible à la plus forte : `values.yaml` du chart, puis chaque fichier `-f` (dans l'ordre), puis chaque `--set`.

> ⚠️ Un chart tiers installe ce que **son auteur** a décidé : Deployments, mais aussi ClusterRoles, CRD, webhooks… Avant d'installer : `helm show values`, `helm template … | less`, origine du chart (éditeur officiel, signature), et **version figée** (`--version`) pour que la même commande installe la même chose demain. C'est la chaîne d'approvisionnement du chapitre 9, appliquée aux charts.

> 💡 Les `--set` passés à l'`upgrade` ne sont **pas** retenus pour la suivante : un `helm upgrade` sans eux reviendrait aux valeurs des fichiers. Gardez vos valeurs dans des **fichiers versionnés** (un par environnement : `valeurs-recette.yaml`, `valeurs-production.yaml`), `--set` étant réservé aux essais.

> 💡 k3s lui-même utilise Helm : Traefik est une release (`helm list -A` affiche `traefik` et `traefik-crd` dans `kube-system`), installée par un contrôleur de k3s à partir d'objets `HelmChart`. On y revient en 11.3.

> 💡 Depuis Helm 4 (celui du labo), `helm install` / `upgrade` appliquent les objets en ***server-side apply***, comme `kubectl apply --server-side` : l'API server fusionne et vérifie lui-même les champs.

### 11.2.2. Kustomize : base et *overlays*

**Kustomize** prend le chemin inverse de Helm : **pas de modèle**. La **base** est faite de manifestes YAML ordinaires, valides et applicables tels quels ; chaque environnement est un ***overlay*** qui décrit les **différences** à appliquer. Kustomize est **intégré à `kubectl`** (`kubectl kustomize`, `kubectl apply -k`) : rien à installer.

L'exemple de `~/demos/11/kustomize/` : un site nginx dont la page vient d'une ConfigMap, décliné en recette et en production.

```
kustomize/
├── base/
│   ├── kustomization.yaml       # liste des ressources + ConfigMap générée
│   ├── deployment.yaml          # nginx:1.28-alpine, 1 réplique, page montée depuis la ConfigMap « page »
│   ├── service.yaml
│   ├── ingress.yaml             # affiche.192.168.56.121.nip.io
│   └── index.html               # contenu de la page
└── overlays/
    ├── recette/
    │   ├── kustomization.yaml   # namespace ch11-recette, nginx 1.29, autre page, autre nom d'hôte
    │   ├── namespace.yaml
    │   └── index.html
    └── production/
        ├── kustomization.yaml   # namespace ch11-production, 3 répliques, ressources
        ├── namespace.yaml
        └── ressources.yaml      # patch : requests / limits
```

La base :

```yaml
# base/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
  - ingress.yaml
configMapGenerator:               # ConfigMap générée à partir d'un fichier ; nom suffixé d'un hachage du contenu
  - name: page
    files:
      - index.html
```

L'*overlay* de recette :

```yaml
# overlays/recette/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ch11-recette
labels:                           # ajouté à tous les objets (et aux modèles de pods)
  - pairs:
      environnement: recette
    includeTemplates: true
resources:
  - namespace.yaml
  - ../../base
images:
  - name: docker.io/library/nginx
    newTag: 1.29-alpine
configMapGenerator:
  - name: page
    behavior: replace             # remplace la ConfigMap de la base
    files:
      - index.html
patches:
  - target:
      kind: Ingress
      name: affiche
    patch: |-
      - op: replace
        path: /spec/rules/0/host
        value: recette.affiche.192.168.56.121.nip.io
```

`kubectl kustomize` **affiche** le résultat sans rien appliquer :

```bash
cd ~/demos/11
kubectl kustomize kustomize/overlays/recette
```

```yaml
apiVersion: v1
kind: Namespace
metadata:
  labels:
    environnement: recette
  name: ch11-recette
---
apiVersion: v1
data:
  index.html: |
    <h1>Affiche — RECETTE</h1>
kind: ConfigMap
metadata:
  labels:
    environnement: recette
  name: page-dbff8bk8hf
  namespace: ch11-recette
---
# … Service …
---
apiVersion: apps/v1
kind: Deployment
metadata:
  labels:
    app: affiche
    environnement: recette
  name: affiche
  namespace: ch11-recette
spec:
  replicas: 1
  # …
    spec:
      containers:
      - image: docker.io/library/nginx:1.29-alpine
        # …
      volumes:
      - configMap:
          name: page-dbff8bk8hf
        name: page
---
# … Ingress, host: recette.affiche.192.168.56.121.nip.io
```

Le namespace, le label, l'étiquette de l'image, le nom d'hôte ont été changés ; la ConfigMap s'appelle `page-dbff8bk8hf`, et la référence dans le Deployment a **suivi**. Appliquons les deux environnements :

```bash
kubectl apply -k kustomize/overlays/recette
kubectl apply -k kustomize/overlays/production
kubectl get deploy -A -l app=affiche -L environnement
curl -s http://recette.affiche.192.168.56.121.nip.io/; curl -s http://affiche.192.168.56.121.nip.io/
```

```
namespace/ch11-recette created
configmap/page-dbff8bk8hf created
service/affiche created
deployment.apps/affiche created
ingress.networking.k8s.io/affiche created
namespace/ch11-production created
configmap/page-h98494bhhb created
service/affiche created
deployment.apps/affiche created
ingress.networking.k8s.io/affiche created
NAMESPACE         NAME      READY   UP-TO-DATE   AVAILABLE   AGE   ENVIRONNEMENT
ch11-production   affiche   3/3     3            3           6s    production
ch11-recette      affiche   1/1     1            1           12s   recette
<h1>Affiche — RECETTE</h1>
<h1>Affiche — version de base</h1>
```

| Champ de `kustomization.yaml` | Effet |
|---|---|
| `resources` | Fichiers YAML ou **dossiers** contenant une `kustomization.yaml` (une base) |
| `namespace` | Place tous les objets dans ce namespace |
| `namePrefix`, `nameSuffix` | Préfixe / suffixe tous les noms (et met à jour les références) |
| `labels` (`includeSelectors`, `includeTemplates`) | Ajoute des labels aux objets, aux modèles de pods, aux sélecteurs |
| `images` | Change le nom, l'étiquette ou le *digest* d'une image, sans toucher aux fichiers |
| `replicas` | Nombre de répliques d'un Deployment ou d'un StatefulSet |
| `configMapGenerator`, `secretGenerator` | Génère une ConfigMap / un Secret depuis des fichiers, des `KEY=valeur` ou un fichier `.env` |
| `patches` | Modifie un objet : patch « stratégique » (extrait de YAML, fusionné) ou patch **JSON 6902** (`op`, `path`, `value`) |

**La ConfigMap générée déclenche un déploiement.** Au chapitre 7, modifier une ConfigMap ne redémarrait pas les pods (le volume se mettait à jour seul, les variables restaient figées). Avec un générateur, le **nom** dépend du contenu :

```bash
echo '<h1>Affiche — version de base, corrigée</h1>' > kustomize/base/index.html
kubectl diff -k kustomize/overlays/production | grep -E '^[-+] .*(name: page|<h1>)'
kubectl apply -k kustomize/overlays/production
kubectl -n ch11-production get cm,rs
```

```
-          name: page-h98494bhhb
+          name: page-72bgm9md8f
+    <h1>Affiche — version de base, corrigée</h1>
+  name: page-72bgm9md8f
namespace/ch11-production unchanged
configmap/page-72bgm9md8f created
service/affiche unchanged
deployment.apps/affiche configured
ingress.networking.k8s.io/affiche unchanged
NAME                         DATA   AGE
configmap/kube-root-ca.crt   1      11s
configmap/page-72bgm9md8f    1      2s
configmap/page-h98494bhhb    1      11s

NAME                                 DESIRED   CURRENT   READY   AGE
replicaset.apps/affiche-589f7b5d48   3         3         3       2s
replicaset.apps/affiche-78965bd69    0         0         0       11s
```

Nouveau contenu, nouveau nom, donc nouveau modèle de pod : le Deployment fait un **déploiement progressif** (chapitre 8), et `rollout undo` reste possible car l'ancienne ConfigMap est **conservée**. La recette, qui remplace la page, n'est pas touchée.

> ⚠️ `kubectl apply -k` **crée et modifie**, mais ne **supprime** pas : un objet retiré de la kustomization (ou une ancienne ConfigMap générée) reste dans le cluster. Supprimez-le explicitement (`kubectl delete`), ou supprimez tout l'environnement avec `kubectl delete -k <overlay>`.

> ⚠️ `secretGenerator` lit des **fichiers** : un mot de passe dans un fichier versionné reste un mot de passe dans Git. Gardez ce fichier hors du dépôt (`.gitignore`), ou créez le Secret par une autre voie (commande, gestionnaire externe de secrets, chapitre 9) ; la kustomization se contente alors d'y faire référence.

> 💡 `kubectl diff -k` avant `apply -k` est le bon réflexe : il montre exactement ce qui va changer dans le cluster.

**Helm ou Kustomize ?**

| | Helm | Kustomize |
|---|---|---|
| Principe | Modèles + valeurs | Base YAML + patchs |
| Installation | Binaire `helm` | Intégré à `kubectl` (`-k`) |
| Lisibilité | Modèles Go parfois touffus (`{{- if … }}`) | YAML ordinaire, ce que l'on lit est ce qui est appliqué |
| Historique, rollback | Oui (releases, révisions) | Non (Git sert d'historique) |
| Distribution | Dépôts de charts, registres OCI ; idéal pour **publier** un logiciel paramétrable | Dossiers Git ; idéal pour **vos** applications et leurs environnements |
| Usage typique | Installer un logiciel tiers (contrôleur d'Ingress, supervision, opérateurs…) | Décliner vos manifestes en dev / recette / production |

Les deux se combinent couramment : on installe les logiciels tiers avec **Helm**, on décline ses propres applications avec **Kustomize**. Les outils de déploiement continu « GitOps » (Argo CD, Flux) comprennent les deux.

---

## 11.3. Étendre Kubernetes

### 11.3.1. CustomResourceDefinitions : de nouveaux types d'objets

L'API de Kubernetes est **extensible** : une **CustomResourceDefinition** (CRD) apprend à l'API server un nouveau **type** d'objet. Une fois la CRD créée, ces objets se manipulent exactement comme les autres : `kubectl get`, `describe`, `apply`, `delete`, RBAC (chapitre 9), stockage dans etcd, validation.

Créons un type `Annonce` (`~/demos/11/crd/annonce-crd.yaml`, extrait) :

```yaml
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: annonces.formation.example.com      # <pluriel>.<groupe>
  labels:
    formation: demo
spec:
  group: formation.example.com
  scope: Namespaced                         # les annonces vivent dans un namespace
  names:
    kind: Annonce
    singular: annonce
    plural: annonces
    shortNames: [ann]
  versions:
    - name: v1
      served: true
      storage: true
      schema:
        openAPIV3Schema:                    # le schéma que l'API server fait respecter
          type: object
          properties:
            spec:
              type: object
              required: [message]
              properties:
                message:  { type: string, maxLength: 80 }
                priorite: { type: integer, minimum: 1, maximum: 5, default: 3 }
      additionalPrinterColumns:             # colonnes affichées par kubectl get
        - { name: Priorité, type: integer, jsonPath: .spec.priorite }
        - { name: Message, type: string, jsonPath: .spec.message }
```

```bash
cd ~/demos/11
kubectl -n ch11 get annonces
kubectl apply -f crd/annonce-crd.yaml
kubectl api-resources --api-group=formation.example.com
```

```
error: the server doesn't have a resource type "annonces"
customresourcedefinition.apiextensions.k8s.io/annonces.formation.example.com created
NAME       SHORTNAMES   APIVERSION                 NAMESPACED   KIND
annonces   ann          formation.example.com/v1   true         Annonce
```

Des objets de ce type (`crd/annonces.yaml`), puis un objet invalide (`crd/annonce-invalide.yaml` : priorité 9, pas de message) :

```bash
kubectl -n ch11 apply -f crd/annonces.yaml
kubectl -n ch11 get annonces
kubectl -n ch11 apply -f crd/annonce-invalide.yaml
```

```
annonce.formation.example.com/soldes created
annonce.formation.example.com/livraison created
NAME        PRIORITÉ   MESSAGE                                        AGE
livraison   3          Livraison offerte dès 50 € d'achat             0s
soldes      1          Soldes d'hiver : -20 % sur tout le catalogue   0s
The Annonce "invalide" is invalid: 
* spec.priorite: Invalid value: 9: spec.priorite in body should be less than or equal to 5
* spec.message: Required value
```

L'API server **valide** les objets selon le schéma, applique les **valeurs par défaut** (`livraison` a reçu la priorité 3) et `kubectl explain annonce.spec` documente le nouveau type. Mais **il ne se passe rien d'autre** : aucune page web n'affiche ces annonces, aucun pod n'est créé. Une CRD ne fait que **stocker** des données structurées.

> 📌 **À retenir** : CRD = un nouveau **nom** dans l'API, avec son schéma. C'est un **contrôleur** qui donne un comportement à ces objets, exactement comme le contrôleur de Deployment donne un comportement aux Deployments (chapitre 5).

Votre cluster en contient déjà une quarantaine, installées par k3s :

```bash
kubectl get crd -o jsonpath='{range .items[*]}{.spec.group}{"\n"}{end}' | sort | uniq -c
kubectl -n kube-system get helmcharts
```

```
      1 formation.example.com
     10 gateway.networking.k8s.io
      2 helm.cattle.io
     15 hub.traefik.io
      2 k3s.cattle.io
     10 traefik.io
NAME              REPO   CHART                                                                        VERSION   TARGETNAMESPACE   BOOTSTRAP   FAILED
gateway-api-crd          https://%{KUBERNETES_API}%/static/charts/gateway-api-crd-1.7.1.tgz                                                   False
traefik                  https://%{KUBERNETES_API}%/static/charts/traefik-42.4.101+up42.4.1.tgz                                               False
traefik-crd              https://%{KUBERNETES_API}%/static/charts/traefik-crd-41.6.101+up42.4.1.tgz                                           False
```

Les ressources `IngressRoute` de Traefik (`traefik.io`), la Gateway API (`gateway.networking.k8s.io`, chapitre 8), et `HelmChart` (`helm.cattle.io`) : un objet `HelmChart` décrit une release Helm voulue, et un contrôleur de k3s l'installe. C'est ainsi que Traefik est arrivé dans votre cluster.

### 11.3.2. Opérateurs : PostgreSQL avec CloudNativePG

Un **opérateur** est un **contrôleur** (un programme qui tourne dans le cluster, en général dans un Deployment) associé à une ou plusieurs **CRD**. Il applique la même boucle de **réconciliation** que les contrôleurs de Kubernetes, mais pour un domaine précis, et il code le **savoir-faire** d'un administrateur : installer, répliquer, basculer, sauvegarder, mettre à jour.

```
                    ┌──────────────────────────────────────────────────────────────┐
  kubectl apply ──► │ objet Cluster « pg »  (CRD clusters.postgresql.cnpg.io)      │
                    │   spec   : 3 instances, PostgreSQL 17, 1 Gi                  │  ◄── état VOULU
                    │   status : primaire pg-2, 3 instances prêtes                 │  ◄── état CONSTATÉ
                    └──────────────────────────────┬───────────────────────────────┘
                                 surveille (watch) │  ▲ écrit le status
                                                   ▼  │
                    ┌──────────────────────────────────────────────────────────────┐
                    │ opérateur CloudNativePG  (Deployment, namespace cnpg-system) │
                    │   boucle : comparer voulu / constaté, puis agir              │
                    └──────────────────────────────┬───────────────────────────────┘
                     crée, répare, promeut, met à jour
                                                   ▼
        pods pg-1, pg-2, pg-3 · PVC · Services pg-rw / pg-ro / pg-r · Secrets pg-app…
```

Au chapitre 7, PostgreSQL tournait dans un **StatefulSet** : Kubernetes garantit un nom stable et un volume par pod, mais **ne sait rien de PostgreSQL**. Une réplication, une bascule, une sauvegarde : tout reste à faire. **CloudNativePG** (projet de la CNCF) est un opérateur PostgreSQL qui fait tout cela.

**Installer l'opérateur.** Un seul manifeste (`~/demos/11/cnpg/cnpg-1.31.0.yaml`, téléchargé depuis le dépôt du projet) :

```bash
cd ~/demos/11
grep -E '^kind:' cnpg/cnpg-1.31.0.yaml | sort | uniq -c
kubectl apply --server-side -f cnpg/cnpg-1.31.0.yaml
kubectl -n cnpg-system rollout status deploy/cnpg-controller-manager
```

```
     16 kind: ClusterRole
      1 kind: ClusterRoleBinding
      1 kind: ConfigMap
     11 kind: CustomResourceDefinition
      1 kind: Deployment
      1 kind: MutatingWebhookConfiguration
      1 kind: Namespace
      1 kind: Service
      1 kind: ServiceAccount
      1 kind: ValidatingWebhookConfiguration
…
deployment "cnpg-controller-manager" successfully rolled out
```

| Élément installé | Rôle |
|---|---|
| 11 **CRD** (`clusters`, `backups`, `scheduledbackups`, `poolers`, `databases`…`.postgresql.cnpg.io`) | Les nouveaux types : une base, une sauvegarde, une sauvegarde planifiée, un *pooler* de connexions… |
| **Deployment** `cnpg-controller-manager` (namespace `cnpg-system`) | L'opérateur lui-même |
| **ClusterRole** `cnpg-manager` + binding | Ses droits : créer pods, PVC, Services, Secrets… **dans tous les namespaces** |
| **Webhooks** de mutation et de validation | Compléter et vérifier les objets `Cluster` **avant** leur enregistrement |
| ClusterRoles `cnpg-*-editor-role` / `-viewer-role` | Rôles prêts à l'emploi pour vos utilisateurs (RBAC, chapitre 9) |

> 💡 `--server-side` (*server-side apply*) est requis par la documentation du projet : les CRD de CloudNativePG sont trop volumineuses pour l'annotation `last-applied-configuration` d'un `apply` classique. L'opérateur peut aussi s'installer avec **Helm** (chart `cloudnative-pg`).

**Décrire la base.** L'état voulu tient en une vingtaine de lignes (`~/demos/11/cnpg/cluster.yaml`) :

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: pg
spec:
  instances: 3                                    # 1 primaire + 2 réplicas en réplication continue
  imageName: ghcr.io/cloudnative-pg/postgresql:17.12-minimal-trixie
  bootstrap:
    initdb:
      database: app                               # base créée au démarrage…
      owner: app                                  # … et son propriétaire ; mot de passe généré (Secret pg-app)
  storage:
    storageClass: local-path
    size: 1Gi
  resources:
    requests: { cpu: 100m, memory: 128Mi }
    limits: { memory: 256Mi }
```

```bash
kubectl create namespace ch11
kubectl -n ch11 apply -f cnpg/cluster.yaml
```

```
Warning: This cluster has no synchronous replication configured. A primary failure can cause data loss for transactions not yet replicated. Consider configuring .spec.postgresql.synchronous to protect against data loss.
cluster.postgresql.cnpg.io/pg created
```

L'avertissement vient du **webhook** de l'opérateur : par défaut, la réplication est **asynchrone**, et une transaction validée sur le primaire peut être perdue s'il tombe avant de l'avoir transmise. C'est un choix (performance contre garantie) que l'opérateur vous rappelle.

Une minute et demie plus tard :

```bash
kubectl -n ch11 get cluster,pods,svc,pvc,secret -o wide
```

```
NAME                            AGE   INSTANCES   READY   STATUS                     PRIMARY
cluster.postgresql.cnpg.io/pg   80s   3           3       Cluster in healthy state   pg-1

NAME       READY   STATUS    RESTARTS   AGE   IP            NODE    NOMINATED NODE   READINESS GATES
pod/pg-1   1/1     Running   0          80s   10.42.2.10    node2   <none>           <none>
pod/pg-2   1/1     Running   0          54s   10.42.1.11    node1   <none>           <none>
pod/pg-3   1/1     Running   0          29s   10.42.0.253   cp1     <none>           <none>

NAME            TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)    AGE   SELECTOR
service/pg-r    ClusterIP   10.43.223.124   <none>        5432/TCP   80s   cnpg.io/cluster=pg,cnpg.io/podRole=instance
service/pg-ro   ClusterIP   10.43.76.201    <none>        5432/TCP   80s   cnpg.io/cluster=pg,cnpg.io/instanceRole=replica
service/pg-rw   ClusterIP   10.43.160.31    <none>        5432/TCP   80s   cnpg.io/cluster=pg,cnpg.io/instanceRole=primary

NAME                         STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   …
persistentvolumeclaim/pg-1   Bound    pvc-683f5225-6cb1-4c7f-80f0-3aac35e605e1   1Gi        RWO            local-path     …
persistentvolumeclaim/pg-2   Bound    pvc-a8f6aad4-5c41-4717-b9b1-727fd2edeb3b   1Gi        RWO            local-path     …
persistentvolumeclaim/pg-3   Bound    pvc-e2c2fac6-2847-412e-8078-3420cff6bd41   1Gi        RWO            local-path     …

NAME                    TYPE                       DATA   AGE
secret/pg-app           kubernetes.io/basic-auth   11     80s
secret/pg-ca            Opaque                     2      80s
secret/pg-replication   kubernetes.io/tls          2      80s
secret/pg-server        kubernetes.io/tls          2      80s
```

| Objet créé par l'opérateur | Rôle |
|---|---|
| Pods `pg-1`, `pg-2`, `pg-3` | Une instance PostgreSQL chacun, **répartis sur les trois nœuds** ; les réplicas sont créés un par un, clonés depuis le primaire |
| PVC `pg-1`… | Un volume par instance |
| Service **`pg-rw`** | Vers le **primaire** (lecture et écriture) : c'est l'adresse à donner à l'application |
| Service **`pg-ro`** | Vers les **réplicas** (lecture seule) |
| Service `pg-r` | Vers n'importe quelle instance |
| Secret **`pg-app`** | Identifiants du propriétaire `app` : `username`, `password`, `dbname`, `host`, `port`, `uri`… |
| Secrets `pg-ca`, `pg-server`, `pg-replication` | Autorité de certification et certificats **TLS** : connexions et réplication chiffrées |

Il n'y a **pas de StatefulSet** : l'opérateur gère directement les pods (`kubectl get pod pg-1 -o jsonpath='{.metadata.ownerReferences[0].kind}'` répond `Cluster`), car il doit choisir lui-même **quel** pod est le primaire, dans quel ordre les créer, lequel promouvoir.

**Se connecter sans voir le mot de passe.** Le Secret `pg-app` s'utilise comme au chapitre 7, par `secretKeyRef` (`~/demos/11/cnpg/client.yaml`, extrait) :

```yaml
      env:                                   # psql lit ces variables
        - name: PGHOST
          value: pg-rw                       # Service qui suit toujours le PRIMAIRE
        - name: PGUSER
          valueFrom: { secretKeyRef: { name: pg-app, key: username } }
        - name: PGPASSWORD
          valueFrom: { secretKeyRef: { name: pg-app, key: password } }
        - name: PGDATABASE
          valueFrom: { secretKeyRef: { name: pg-app, key: dbname } }
```

```bash
kubectl -n ch11 describe secret pg-app | sed -n '/^Data/,$p'
kubectl -n ch11 apply -f cnpg/client.yaml
kubectl -n ch11 exec client -- psql -c "CREATE TABLE messages(id serial PRIMARY KEY, texte text, ecrit_sur text DEFAULT inet_server_addr());" \
  -c "INSERT INTO messages(texte) VALUES ('avant la panne');"
kubectl -n ch11 exec client -- psql -h pg-ro -c "SELECT *, inet_server_addr() AS lu_sur, pg_is_in_recovery() FROM messages;"
```

```
Data
====
dbname:         3 bytes
fqdn-jdbc-uri:  138 bytes
fqdn-uri:       119 bytes
host:           5 bytes
jdbc-uri:       120 bytes
password:       64 bytes
pgpass:         84 bytes
port:           4 bytes
uri:            101 bytes
user:           3 bytes
username:       3 bytes
CREATE TABLE
INSERT 0 1
 id |     texte      |   ecrit_sur   |   lu_sur    | pg_is_in_recovery 
----+----------------+---------------+-------------+-------------------
  1 | avant la panne | 10.42.2.10/32 | 10.42.0.253 | t
(1 row)
```

La ligne a été écrite sur le primaire (`10.42.2.10`, `pg-1`) et lue sur un réplica (`10.42.0.253`, `pg-3`, `pg_is_in_recovery` = `t`) : la réplication fonctionne. Le mot de passe (64 caractères, généré) n'a été affiché nulle part ; seul le RBAC décide qui peut lire le Secret.

**Panne du primaire.** On supprime le pod du primaire, et on écrit chaque seconde par `pg-rw` :

```bash
kubectl -n ch11 delete pod pg-2 --wait=false      # le primaire du moment (colonne PRIMARY)
for i in $(seq 1 20); do
  echo "$(date +%T) $(kubectl -n ch11 exec client -- psql -tAc "INSERT INTO messages(texte) VALUES ('essai $i') RETURNING ecrit_sur" 2>&1 | head -1) | $(kubectl -n ch11 get cluster pg --no-headers -o custom-columns=S:.status.phase,P:.status.currentPrimary)"
  sleep 1
done
```

```
14:54:05 psql: error: connection to server at "pg-rw" (10.43.160.31), port 5432 failed: Connection refused | Failing over   pg-2
14:54:06 psql: error: connection to server at "pg-rw" (10.43.160.31), port 5432 failed: timeout expired | Waiting for the instances to become active   pg-1
14:54:10 10.42.2.15/32 | Waiting for the instances to become active   pg-1
14:54:12 10.42.2.15/32 | Waiting for the instances to become active   pg-1
…
14:54:18 10.42.2.15/32 | Cluster in healthy state   pg-1
```

En **cinq secondes**, l'opérateur a constaté la perte du primaire, **promu** le réplica le plus avancé (`pg-1`), et déplacé le Service `pg-rw` vers lui ; les écritures reprennent sans rien changer côté client. Puis il a recréé l'instance perdue, qui rejoint le groupe comme **réplica**. Les lignes écrites avant la panne sont toujours là.

> ⚠️ Le client du labo abandonne une connexion au bout de 3 secondes (`PGCONNECT_TIMEOUT`). Sans ce réglage, un premier essai est resté **80 secondes** bloqué sur l'ancienne adresse, alors que la bascule était terminée : une application doit avoir des **délais de connexion courts** et **réessayer**, sinon la haute disponibilité de la base ne lui sert à rien.

**StatefulSet ou opérateur ?**

| | StatefulSet (chapitre 7) | CloudNativePG |
|---|---|---|
| Ce que vous écrivez | StatefulSet, Service *headless*, Secret, sondes, (CronJob de sauvegarde, chapitre 8) | Un objet `Cluster` d'une vingtaine de lignes |
| Mot de passe | Créé par vous (`openssl rand`, chapitre 7) | **Généré** par l'opérateur, dans un Secret |
| Réplication | Aucune : chaque pod a sa base, indépendante | Primaire + réplicas en réplication continue |
| Panne du pod de la base | Le pod est recréé **au même endroit** (volume `local-path`) ; coupure jusqu'au redémarrage | **Bascule** vers un réplica en quelques secondes |
| Panne du **nœud** | Le pod attend le retour du nœud (volume local) : base indisponible | Un réplica d'un autre nœud est promu ; l'instance perdue est recréée ailleurs |
| Adresse pour l'application | `db` (Service headless) | `pg-rw` (primaire), `pg-ro` (lectures) |
| Sauvegardes | CronJob `pg_dump` à écrire (chapitre 8) | Objets `Backup` / `ScheduledBackup` vers un stockage objet (compatible S3) |
| Mises à jour de PostgreSQL | Changer l'image, redémarrage complet | Mise à jour progressive : réplicas d'abord, puis bascule |
| Ce que vous devez maîtriser | Kubernetes | Kubernetes **et** l'opérateur (ses CRD, ses versions, ses mises à jour) |

> 📌 **À retenir** : un opérateur transforme une procédure d'exploitation (« si le primaire tombe, promouvoir le réplica le plus à jour, rediriger les clients, reconstruire l'ancien ») en **code** qui tourne en permanence. On décrit le **quoi** (`instances: 3`), l'opérateur se charge du **comment**.

> ⚠️ Un opérateur est un composant **puissant** : il a des droits sur tout le cluster (ClusterRole `cnpg-manager`), installe des webhooks qui interceptent des requêtes à l'API server, et doit lui-même être **mis à jour**. Choisissez des opérateurs maintenus et largement utilisés (projets de la CNCF, éditeurs reconnus), et lisez ce qu'ils installent. L'opérateur du labo est en `imagePullPolicy: Always` : son pod a besoin d'accéder au registre `ghcr.io` pour (re)démarrer.

> 💡 D'autres opérateurs courants : **cert-manager** (certificats TLS, objets `Certificate`), **Prometheus Operator** (supervision, objets `ServiceMonitor`), **Strimzi** (Kafka), les opérateurs de bases de données (MariaDB, MongoDB, Redis…). Catalogue : <https://operatorhub.io>.

---

## Résumé

| Notion | À retenir |
|---|---|
| Compose → Kubernetes | Service Compose → Deployment + Service ; volume → PVC ; `environment` → `env` ; `depends_on` → rien |
| **Kompose** | `kompose convert -f compose.yaml -o dossier/` ; pas de port = pas de Service ; labels `kompose.*` pour guider ; **à relire** : Secrets, sondes, ressources, Ingress, StatefulSet, sécurité |
| `podman kube generate` | Exporte un pod qui tourne : **un seul pod** pour tout le projet, secrets et santé perdus |
| **Helm** | Chart (modèles + `values.yaml`), values (`-f`, `--set`), **release** (une installation), révisions ; `install`, `upgrade`, `history`, `rollback`, `template`, `uninstall` ; état dans des Secrets `sh.helm.release.v1.*` |
| **Kustomize** | Base YAML + **overlays** ; `namespace`, `labels`, `images`, `replicas`, `patches`, générateurs ; `kubectl kustomize`, `diff -k`, `apply -k`, `delete -k` ; pas de suppression automatique |
| ConfigMap générée | Nom suffixé d'un **hachage** : un changement de contenu déclenche un déploiement progressif |
| Helm ou Kustomize | Helm pour **installer** des logiciels tiers ; Kustomize pour **décliner** ses propres manifestes |
| **CRD** | Nouveau type d'objet dans l'API : stocké, validé (schéma OpenAPI), soumis au RBAC… mais **inerte** sans contrôleur |
| **Opérateur** | Contrôleur + CRD : boucle de réconciliation qui code le savoir-faire d'exploitation |
| **CloudNativePG** | `Cluster` (instances, stockage, bootstrap) → pods, PVC, Services `-rw` / `-ro` / `-r`, Secret `-app` ; bascule automatique en quelques secondes |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Kompose** | Outil qui traduit un fichier Compose en manifestes Kubernetes |
| **Chart** | Paquet Helm : modèles de manifestes, valeurs par défaut, métadonnées |
| ***Values*** | Paramètres d'un chart, fournis à l'installation (`values.yaml`, `-f`, `--set`) |
| ***Release*** | Une installation nommée d'un chart dans un namespace |
| **Révision** | Version numérotée d'une release (chaque `install`, `upgrade`, `rollback`) |
| **Kustomize** | Outil de personnalisation de manifestes YAML sans modèle, intégré à `kubectl` (`-k`) |
| **Base** | Ensemble de manifestes communs, décrit par une `kustomization.yaml` |
| ***Overlay*** | Variante d'une base (un environnement), décrite par les différences à appliquer |
| **Générateur** | `configMapGenerator` / `secretGenerator` : crée une ConfigMap / un Secret au nom suffixé d'un hachage du contenu |
| **Patch** | Modification partielle d'un objet : stratégique (extrait YAML fusionné) ou JSON 6902 (`op`, `path`, `value`) |
| **CRD** (*CustomResourceDefinition*) | Déclaration d'un nouveau type d'objet dans l'API de Kubernetes |
| **Ressource personnalisée** (*custom resource*) | Un objet d'un type défini par une CRD (ex. un `Cluster` CloudNativePG) |
| **Opérateur** | Contrôleur qui gère des ressources personnalisées en appliquant le savoir-faire d'exploitation d'un logiciel |
| **Réconciliation** | Boucle d'un contrôleur : comparer l'état voulu (`spec`) à l'état constaté (`status`) et agir pour les rapprocher |
| ***Webhook* d'admission** | Appel de l'API server vers un service, pour compléter (*mutating*) ou vérifier (*validating*) un objet avant de l'enregistrer |
| **Primaire / réplica** | Instance PostgreSQL qui accepte les écritures / copie en lecture seule, alimentée en continu par le primaire |
| **Bascule** (*failover*) | Promotion d'un réplica en primaire quand le primaire est perdu |

---

## Travaux pratiques

> Sur **`cp1`**, en tant que `vagrant`, dans un dossier `~/tp11` (`cp -r ~/demos/11 ~/tp11`) et un namespace `tp11` (sauf mention contraire), supprimés à la fin. Solutions : [Exercices/11_DeDockerAKubernetes.md](Exercices/11_DeDockerAKubernetes.md).
>
> En salle, ce chapitre est une **démonstration commentée** : ces TP se font en autonomie.

### TP 1 — De Compose à Kubernetes

1. Convertissez `compose.yaml` avec Kompose dans un dossier `k8s/`. Quels objets sont produits pour chaque service ? Lisez les avertissements.
2. Appliquez le résultat dans `tp11`. Que devient l'API ? Trouvez la cause avec la méthode du chapitre 10.
3. Corrigez **les manifestes produits** (pas le fichier Compose) pour que l'API fonctionne : Service de la base, mot de passe dans un Secret (créé par une commande, pas dans un fichier), sonde *readiness* de l'API. Testez avec un pod client (`wget -qO- http://api:3000/items`).
4. Citez trois autres points à revoir avant une mise en production.

### TP 2 — Helm

1. Lisez les valeurs du chart `helm/podinfo-7.0.0.tgz`. Écrivez un fichier `valeurs-tp.yaml` : 2 répliques, le message « TP 11 », un Ingress sur `podinfo-tp.192.168.56.121.nip.io`, des *requests* de `10m` CPU et `32Mi` de mémoire.
2. Installez la release `tp` dans `tp11`, et vérifiez avec `curl`. Quels objets ont été créés ? Où Helm garde-t-il la trace de l'installation ?
3. Passez à 3 répliques **par le fichier**, puis faites une mise à jour **ratée** exprès (`--set replicaCount=abc`). Que dit Helm ? Que montre `helm history` ? Revenez à la dernière révision qui fonctionnait.
4. Désinstallez la release. Que reste-t-il dans le namespace ?

### TP 3 — Kustomize

1. Ajoutez un troisième *overlay* `formation` à `kustomize/` : namespace `tp11-formation`, nom d'hôte `formation.affiche.192.168.56.121.nip.io`, 2 répliques, image `nginx:1.29-alpine`, label `environnement: formation`, et une page générée à partir d'un **littéral** (`literals:`) plutôt que d'un fichier.
2. Affichez le résultat avec `kubectl kustomize`, puis appliquez-le. Testez avec `curl`.
3. Modifiez la page (dans `kustomization.yaml`). Que montre `kubectl diff -k` ? Appliquez : que deviennent les pods, et l'ancienne ConfigMap ? Revenez en arrière avec `kubectl rollout undo` : pourquoi est-ce possible ?
4. Retirez le Service de la base (`resources` de `base/kustomization.yaml`) et réappliquez l'*overlay*. Le Service a-t-il disparu ? Remettez la base en état.

### TP 4 — Un opérateur PostgreSQL

1. Installez l'opérateur CloudNativePG s'il ne l'est pas déjà (`kubectl get crd clusters.postgresql.cnpg.io`). Combien de CRD apporte-t-il ? Dans quel namespace tourne-t-il ?
2. Dans `tp11`, créez un `Cluster` nommé `notes` de **2** instances, base `notes`, propriétaire `notes`, 1 Gi. Quels objets l'opérateur a-t-il créés ? Sur quels nœuds sont les instances ? Quelle instance est le primaire ?
3. Sans afficher le mot de passe, connectez-vous à la base par un pod client et créez une table avec une ligne. Relisez-la **sur le réplica**. Essayez d'y écrire : que se passe-t-il ?
4. Passez à 3 instances (`kubectl patch` ou fichier). Puis supprimez le pod **primaire** : combien de temps dure la bascule ? Quel pod devient primaire ? Que devient l'ancien ?
5. Comparez avec le StatefulSet du TP 7.2 : qu'avez-vous **écrit** ici, et qu'avez-vous **obtenu** en plus ?

### Exercice d'application

> **[Boutique, saison 7](exercices/11_DeDockerAKubernetes/boutique/README.md)** : empaqueter la boutique avec Kustomize (une base, une recette, une production), puis remplacer le StatefulSet PostgreSQL par un `Cluster` CloudNativePG et vérifier la bascule en production. Corrigé : [exercices/solutions/11_DeDockerAKubernetes/boutique/](exercices/solutions/11_DeDockerAKubernetes/boutique/README.md).

---

➡️ **Suite** : [Projet fil rouge](12_ProjetFilRouge.md)
