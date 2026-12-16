# Chapitre 4 — Pods et intégration systemd

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - créer des **pods** Podman et expliquer le rôle du conteneur **infra** et des namespaces partagés ;
> - produire un manifeste **Kubernetes** à partir de conteneurs existants (`podman kube generate`) et rejouer un manifeste avec Podman (`podman kube play`, `podman kube down`) ;
> - savoir ce que Podman reprend d'un manifeste Kubernetes (Secret, ConfigMap, PVC, sondes, limites) et ce qu'il **ignore** ;
> - transformer conteneurs, volumes, réseaux, pods et manifestes en **services systemd** avec **Quadlet** ;
> - faire démarrer des services **rootless** au boot (*linger*) et consulter leurs journaux ;
> - mettre à jour automatiquement un conteneur, avec **retour arrière** en cas d'échec (`podman auto-update`) ;
> - choisir entre Docker et Podman selon le contexte.

> 💡 Prérequis : chapitres [2](02_PodmanArchitectureRootless.md) et [3](03_PodmanAuQuotidien.md). Ce chapitre reprend et approfondit les sections 14.2.2 à 14.3 de la formation Docker avancée. Les commandes se lancent sur **`node1`** en tant que `vagrant` (le *linger* est activé pour `vagrant` dans le labo). Il fait le **pont** vers Kubernetes : les pods et les manifestes YAML rencontrés ici reviennent tels quels à partir du chapitre 5.

---

## Sommaire

- [Du conteneur au service](#du-conteneur-au-service)
- [4.1. Les pods Podman](#41-les-pods-podman)
  - [4.1.1. Pod et conteneur *infra*](#411-pod-et-conteneur-infra)
  - [4.1.2. Partage du réseau et des namespaces](#412-partage-du-réseau-et-des-namespaces)
- [4.2. Le pont vers Kubernetes](#42-le-pont-vers-kubernetes)
  - [4.2.1. `podman kube generate`](#421-podman-kube-generate)
  - [4.2.2. `podman kube play` et `podman kube down`](#422-podman-kube-play-et-podman-kube-down)
- [4.3. Quadlet](#43-quadlet)
  - [4.3.1. Unités `.container`, `.volume`, `.network`, `.pod`, `.kube`](#431-unités-container-volume-network-pod-kube)
  - [4.3.2. Services rootless et *linger*](#432-services-rootless-et-linger)
  - [4.3.3. Mises à jour automatiques (`podman auto-update`)](#433-mises-à-jour-automatiques-podman-auto-update)
- [4.4. Docker ou Podman ?](#44-docker-ou-podman-)
  - [4.4.1. Différences de comportement à connaître](#441-différences-de-comportement-à-connaître)
  - [4.4.2. Critères de choix](#442-critères-de-choix)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Du conteneur au service

Jusqu'ici, nos conteneurs étaient lancés **à la main** : `podman run`, et ils vivent tant que personne ne les arrête… ou que la machine ne redémarre pas. Pour exploiter une application, il manque trois choses :

| Besoin | Docker | Podman |
|---|---|---|
| **Regrouper** des conteneurs qui travaillent ensemble | Compose, `--network container:` | **Pods** (4.1) |
| **Décrire** l'application dans un fichier | `compose.yaml` | **YAML Kubernetes** (4.2) |
| **Démarrer au boot**, superviser, mettre à jour | Le démon (`restart: always`) | **systemd** + **Quadlet** (4.3) |

```
podman run ──▶ pod ──▶ podman kube generate ──▶ YAML Kubernetes ──▶ Quadlet .kube ──▶ service systemd
   (ch. 3)    (4.1)          (4.2)                  │                    (4.3)           (boot, journaux,
                                                     └──▶ kubectl apply (ch. 6)            mises à jour)
```

---

## 4.1. Les pods Podman

### 4.1.1. Pod et conteneur *infra*

Un **pod** est un groupe de conteneurs qui **partagent** certains namespaces, à commencer par le **réseau** : c'est exactement la notion de pod de Kubernetes, d'où le nom de Podman (*Pod Manager*). Docker n'a pas d'équivalent natif.

Chaque pod possède un conteneur **infra**, créé avec le pod : il **détient** les namespaces partagés, et les autres conteneurs du pod s'y joignent. C'est l'équivalent du conteneur *pause* de Kubernetes (chapitre 1). Les ports se publient **sur le pod**, à sa création.

```bash
podman pod create --name demo --infra-name demo-infra -p 8081:80
podman ps -a --pod --format '{{.Names}} {{.Image}} {{.PodName}} {{.Status}}'
```

```
demo-infra localhost/podman-pause:5.4.2-1766335321 demo Created
```

> 💡 `--infra-name` donne un nom lisible au conteneur infra (sinon `<id du pod>-infra`).

```bash
podman run -d --pod demo --name srv nginx:1.28-alpine
podman run --rm --pod demo alpine:3.22 sh -c 'wget -qO- http://127.0.0.1:80 | grep -o "<title>.*</title>"; hostname'
podman pod ls --format '{{.Name}} {{.Status}} {{.NumberOfContainers}}'
```

```
<title>Welcome to nginx!</title>
demo
demo Running 2
```

Le conteneur client joint nginx par **`127.0.0.1`** : ils partagent la même pile réseau. Le nom d'hôte est celui du **pod**.

Le conteneur infra n'exécute **rien** d'utile : son image `podman-pause` (construite localement par Podman) lance **`catatonit`**, un minuscule processus *init* qui attend.

```bash
ps -o pid,ppid,user,args --forest -u vagrant | grep -E 'catatonit|nginx: master' | grep -v grep
```

```
   6221       1 vagrant  /usr/bin/conmon … -n demo-infra …
   6223    6221 vagrant   \_ /catatonit -P
   6227       1 vagrant  /usr/bin/conmon … -n srv …
   6230    6227 vagrant   \_ nginx: master process nginx -g daemon off;
```

| Commande | Rôle |
|---|---|
| `podman pod create --name p -p 8080:80` | Crée un pod (et son conteneur infra), ports publiés |
| `podman run --pod p …` | Lance un conteneur dans le pod |
| `podman pod ls`, `podman ps --pod` | Liste les pods, les conteneurs avec leur pod |
| `podman pod start / stop / restart p` | Agit sur **tous** les conteneurs du pod |
| `podman pod rm -f p` | Supprime le pod **et** ses conteneurs |
| `podman pod stats`, `podman pod top p` | Consommation, processus de tout le pod |
| `podman pod inspect p` | Namespaces partagés, ports, conteneur infra |

> ⚠️ **Les ports se décident à la création du pod**. `podman run --pod demo -p 9090:80 …` est refusé : les ports appartiennent au conteneur infra, qui détient le réseau. Pour ajouter un port, il faut recréer le pod.

### 4.1.2. Partage du réseau et des namespaces

Par défaut, un pod partage les namespaces **réseau**, **UTS** (nom d'hôte) et **IPC** :

```bash
podman pod inspect demo | jq -c '.[0].SharedNamespaces'
```

```
["uts","ipc","net"]
```

Comparons les namespaces de nginx et du conteneur infra :

```bash
P=$(podman inspect -f '{{.State.Pid}}' srv)
I=$(podman inspect -f '{{.State.Pid}}' demo-infra)
for ns in net uts ipc pid mnt cgroup; do [ "$(readlink /proc/$P/ns/$ns)" = "$(readlink /proc/$I/ns/$ns)" ] && echo "$ns partagé" || echo "$ns séparé"; done
```

```
net partagé
uts partagé
ipc partagé
pid séparé
mnt séparé
cgroup séparé
```

```
                        Pod « demo »
  ┌──────────────────────────────────────────────────────┐
  │  namespaces partagés : net (127.0.0.1, ports), uts, ipc │
  │                                                      │
  │  ┌───────────┐   ┌───────────┐   ┌───────────┐       │
  │  │  infra    │   │  srv      │   │  client   │       │
  │  │ catatonit │   │  nginx :80│◀──│ wget      │       │
  │  └───────────┘   └───────────┘   └───────────┘       │
  │  chacun garde : système de fichiers (mnt), PID       │
  └──────────────────────────────────────────────────────┘
          ▲  -p 8081:80 (publié par le pod)
```

Conséquences directes, **identiques** dans Kubernetes :

- les conteneurs d'un pod se joignent par **`localhost`** ;
- deux conteneurs d'un même pod ne peuvent **pas** écouter sur le **même port** :

```bash
podman run -d --pod demo --name srv2 nginx:1.29-alpine
podman logs srv2 2>&1 | grep emerg | head -1
```

```
2026/12/14 12:27:49 [emerg] 1#1: bind() to 0.0.0.0:80 failed (98: Address in use)
```

- chaque conteneur garde **son** système de fichiers et **ses** processus. L'option `--share` choisit les namespaces partagés : `--share +pid` ajoute les PID, ce qui permet à un conteneur de voir (et de signaler) les processus des autres :

```bash
podman pod create --name p2 --share +pid
podman run -d --pod p2 alpine:3.22 sleep 300
podman run --rm --pod p2 alpine:3.22 ps -o pid,args
```

```
PID   COMMAND
    1 /catatonit -P
    2 sleep 300
    3 ps -o pid,args
```

> 📌 **À retenir** : un pod regroupe des conteneurs **fortement couplés** (une application et son *sidecar* : proxy, collecteur de journaux, agent). Ce n'est **pas** l'unité pour une application 3 tiers complète en production : dans Kubernetes, chaque tier aura son propre pod, pour être mis à l'échelle et redémarré indépendamment (chapitre 6). Pour un poste de développement ou un petit serveur, mettre toute la pile dans un pod reste pratique.

---

## 4.2. Le pont vers Kubernetes

### 4.2.1. `podman kube generate`

`podman kube generate` (anciennement `podman generate kube`) **exporte** un pod ou des conteneurs existants en manifeste **Kubernetes** :

```bash
podman volume create site
podman run -d --pod demo --name cache -e MODE=test -v site:/data alpine:3.22 sleep infinity
podman kube generate demo
```

```yaml
# Save the output of this file and use kubectl create -f to import
# it into Kubernetes.
#
# Created with podman-5.4.2
apiVersion: v1
kind: Pod
metadata:
  annotations:
    io.kubernetes.cri-o.SandboxID/cache: b2620589df8b…
    io.kubernetes.cri-o.SandboxID/srv: b2620589df8b…
    io.podman.annotations.infra.name: demo-infra
  creationTimestamp: "2026-12-14T12:28:09Z"
  labels:
    app: demo
  name: demo
spec:
  containers:
  - args:
    - nginx
    - -g
    - daemon off;
    image: docker.io/library/nginx:1.28-alpine
    name: srv
    ports:
    - containerPort: 80
      hostPort: 8081
  - command:
    - sleep
    - infinity
    env:
    - name: MODE
      value: test
    image: docker.io/library/alpine:3.22
    name: cache
    volumeMounts:
    - mountPath: /data
      name: site-pvc
  volumes:
  - name: site-pvc
    persistentVolumeClaim:
      claimName: site
```

| Côté Podman | Devient dans le YAML |
|---|---|
| Pod | `kind: Pod` (ou `Deployment`, `DaemonSet`, `Job` avec `--type`) |
| Conteneur | Entrée de `spec.containers` (`image`, `command`/`args`, `env`) |
| Port publié du pod | `containerPort` + **`hostPort`** |
| Volume nommé | Volume `persistentVolumeClaim` (`claimName` = nom du volume) |
| *Bind mount* | Volume `hostPath` |
| Utilisateur, capabilities, lecture seule | `securityContext` |

| Option | Effet |
|---|---|
| `-s`, `--service` | Ajoute un objet `Service` de type **NodePort** (port choisi au hasard dans 30000-32767) et **retire** les `hostPort` |
| `--type deployment` (`daemonset`, `job`) | Produit un `Deployment` (avec `--replicas n`) au lieu d'un `Pod` |
| `-f fichier.yaml` | Écrit dans un fichier |

**Ce qui n'est pas exporté**, et qu'il faudra ajouter à la main pour Kubernetes :

| Élément Podman | Dans le YAML généré |
|---|---|
| **Secrets** (`--secret`) | **Perdus** : ni objet `Secret`, ni variable ; seule une éventuelle variable qui pointe vers le fichier (`…_FILE=/run/secrets/…`) reste, et pointe dans le vide |
| **Contrôles de santé** (`--health-cmd`) | **Perdus** : pas de `livenessProbe` / `readinessProbe` |
| Politique de redémarrage, limites | Partiellement |
| Ports d'un pod | Attachés au **premier** conteneur de la liste, quel qu'il soit |
| Réseaux créés, alias DNS | Sans équivalent (dans Kubernetes : objets `Service`) |

> ⚠️ `kube generate` produit un **point de départ**, pas un manifeste prêt pour la production : à relire et compléter systématiquement (secrets, sondes, ressources, `securityContext`, un pod par tier). On y revient au chapitre 11 avec Kompose.

### 4.2.2. `podman kube play` et `podman kube down`

À l'inverse, `podman kube play` **exécute** un manifeste Kubernetes avec Podman, **sans cluster**. Il comprend les objets les plus courants :

```bash
cat ~/demos/04/app.yaml     # Secret + ConfigMap + PVC + Deployment (2 réplicas) + Service NodePort
podman kube play ~/demos/04/app.yaml
```

```
time="…" level=warning msg="Limiting replica count to 1, more than one replica is not supported by Podman"
Volumes:
db-data
Secrets:
00522bddd580df7dc2cf1a441
Pod:
040f299cb6743e23fc25d65b40907fa537d3acddd6a4649091545b988dbe7f55
Container:
5f064c355fe386d691d278bf3777d70bb1bf1a2f70dc18c15bed8a28086b875f
```

```bash
podman ps --pod --format '{{.Names}} {{.PodName}} {{.Status}} {{.Ports}}'
podman volume ls --format '{{.Name}}'; podman secret ls --format '{{.Name}}'
podman inspect db-pod-postgres --format 'mem={{.HostConfig.Memory}} cpu={{.HostConfig.NanoCpus}} restart={{.HostConfig.RestartPolicy.Name}}'
podman inspect db-pod-postgres --format '{{.Config.Healthcheck}}'
```

```
040f299cb674-infra db-pod Up 8 seconds 0.0.0.0:15432->5432/tcp
db-pod-postgres db-pod Up 8 seconds (healthy) 0.0.0.0:15432->5432/tcp
db-data
db-creds
mem=268435456 cpu=500000000 restart=always
{[CMD pg_isready -U app] 0s 0s 5s 1s 3}
```

| Objet ou champ Kubernetes | Traduction Podman |
|---|---|
| `Pod`, `Deployment`, `DaemonSet`, `Job` | Un **pod** nommé `<nom>-pod` (Deployment), conteneurs `<pod>-<conteneur>` |
| `replicas: n` | **Ramené à 1** (avertissement) |
| `Secret` | **Secret Podman** (`podman secret ls`) |
| `ConfigMap` | Lu pour `env` / `envFrom` / volumes |
| `PersistentVolumeClaim` | **Volume nommé** Podman (créé s'il n'existe pas, **réutilisé** s'il existe) |
| `hostPort` | Port publié sur l'hôte |
| `livenessProbe` / `readinessProbe` | **Contrôle de santé** Podman |
| `resources.limits` | Limites cgroups (mémoire, CPU) |
| `restartPolicy` | Politique de redémarrage (`Always` par défaut) |
| `securityContext` | Utilisateur, capabilities, lecture seule… |
| **`Service`** | **Ignoré** (aucun port NodePort ouvert : seuls les `hostPort` comptent) |
| `Ingress`, `NetworkPolicy`, RBAC… | Ignorés |

```bash
ss -ltn | grep -E '15432|30432'
```

```
LISTEN 0      4096               *:15432            *:*
```

Le `hostPort` 15432 est publié ; le `nodePort` 30432 du Service ne l'est pas.

`podman kube down` défait ce que `kube play` a créé :

```bash
podman kube down ~/demos/04/app.yaml
podman volume ls --format '{{.Name}}'
```

```
Pods stopped:
0cf2f60a5d2e…
Pods removed:
0cf2f60a5d2e…
Secrets removed:
d782ac3fad61b8a08c8b08f23
Volumes removed:
db-data
```

La liste `Volumes removed:` est **vide** : la ligne `db-data` est la sortie de `podman volume ls`. Sans option, `kube down` supprime pods et **secrets** mais **conserve** les volumes.

> ⚠️ `podman kube down --force` supprime **aussi** les volumes, donc les **données**. Inversement, au `kube play` suivant, le volume existant est **réutilisé** : c'est ce qui rend les données persistantes… et ce qui fait qu'un nouveau mot de passe PostgreSQL n'est **pas** pris en compte, la base étant déjà initialisée.

| Option de `kube play` | Effet |
|---|---|
| `--replace` | Supprime et recrée les pods existants du même nom |
| `--network réseau` | Relie les pods à un réseau créé (DNS entre pods) |
| `--publish 8080:80` | Publie un port supplémentaire |
| `--configmap fichier.yaml` | ConfigMap fournie dans un fichier séparé |
| `--build` | Construit les images à partir de dossiers locaux portant le nom de l'image |
| `--start=false` | Crée sans démarrer |

> 📌 **À retenir** : `kube play` / `kube generate` font de Podman un **banc d'essai Kubernetes** sur un poste ou un petit serveur : le même YAML (à quelques champs près : `hostPort`, Service) tourne avec Podman puis avec `kubectl apply` (chapitre 6). Mais Podman ne fait **pas** d'orchestration : un seul nœud, une seule réplique, pas de Service, pas de reprogrammation.

---

## 4.3. Quadlet

### 4.3.1. Unités `.container`, `.volume`, `.network`, `.pod`, `.kube`

Sans démon, **qui** relance les conteneurs au démarrage de la machine, et **qui** les surveille ? La réponse de Podman est **systemd**, le gestionnaire de services de Linux. **Quadlet** (intégré à Podman depuis la version 4.4) traduit de **courts fichiers déclaratifs** en **services systemd** complets.

| Emplacement | Pour |
|---|---|
| `~/.config/containers/systemd/` | Services **rootless** de l'utilisateur (`systemctl --user`) |
| `/etc/containers/systemd/` | Services **rootful** (`systemctl`), comme le registre du labo sur `cp1` |

| Fichier | Décrit | Service généré |
|---|---|---|
| `nom.container` | Un conteneur (≈ `podman run`) | `nom.service` |
| `nom.volume` | Un volume nommé `systemd-nom` | `nom-volume.service` |
| `nom.network` | Un réseau nommé `systemd-nom` | `nom-network.service` |
| `nom.pod` | Un pod | `nom-pod.service` |
| `nom.kube` | Un manifeste Kubernetes (≈ `podman kube play`) | `nom.service` |
| `nom.image`, `nom.build` | Une image à tirer, à construire | `nom-image.service`, `nom-build.service` |

**Exemple : PostgreSQL avec son réseau, son volume et un secret.**

```bash
printf 'S3cr3t' | podman secret create app-db-mdp -
mkdir -p ~/.config/containers/systemd
cp ~/demos/04/quadlet/* ~/.config/containers/systemd/
cat ~/.config/containers/systemd/app.network ~/.config/containers/systemd/app-db.volume
```

```ini
[Network]
Subnet=10.90.0.0/24
[Volume]
Label=app=demo
```

```ini
# ~/.config/containers/systemd/app-db.container
[Unit]
Description=Base PostgreSQL (Quadlet)

[Container]
ContainerName=app-db
Image=docker.io/library/postgres:17-alpine
Network=app.network                               # référence au fichier .network
Volume=app-db.volume:/var/lib/postgresql/data     # référence au fichier .volume
Environment=POSTGRES_DB=app POSTGRES_USER=app
Secret=app-db-mdp,type=env,target=POSTGRES_PASSWORD
HealthCmd=pg_isready -U app -d app
HealthInterval=5s
Notify=healthy                                    # « démarré » = contrôle de santé OK

[Service]
Restart=always

[Install]
WantedBy=default.target                           # démarré avec la session (et au boot avec linger)
```

Les sections `[Unit]`, `[Service]` et `[Install]` sont du **systemd** standard ; seule la section `[Container]` est propre à Quadlet. Ses clés reprennent les options de `podman run` :

| Clé Quadlet | Option `podman run` |
|---|---|
| `Image=` | image |
| `ContainerName=` | `--name` (par défaut : `systemd-<nom>`) |
| `PublishPort=8080:80` | `-p` |
| `Volume=`, `Network=`, `Pod=` | `-v`, `--network`, `--pod` (`.volume`, `.network`, `.pod` désignent les fichiers Quadlet) |
| `Environment=`, `EnvironmentFile=`, `Secret=` | `-e`, `--env-file`, `--secret` |
| `Exec=` | commande et arguments après l'image |
| `HealthCmd=`, `HealthInterval=`, `HealthOnFailure=` | `--health-*` |
| `User=`, `UserNS=`, `ReadOnly=`, `DropCapability=` | `--user`, `--userns`, `--read-only`, `--cap-drop` |
| `AutoUpdate=registry` | label `io.containers.autoupdate=registry` (4.3.3) |
| `Notify=healthy` | le service n'est « démarré » qu'une fois le conteneur sain |
| `PodmanArgs=` | toute autre option |

Après chaque modification, on demande à systemd de **régénérer** les unités :

```bash
systemctl --user daemon-reload
/usr/libexec/podman/quadlet -dryrun -user 2>/dev/null | grep -E '^---|^ExecStart=|^Requires='
```

```
---app-db-volume.service---
ExecStart=/usr/bin/podman volume create --ignore --label app=demo systemd-app-db
---app-network.service---
ExecStart=/usr/bin/podman network create --ignore --subnet 10.90.0.0/24 systemd-app
---app-db.service---
Requires=app-network.service
Requires=app-db-volume.service
ExecStart=/usr/bin/podman run --name app-db --cidfile=%t/%N.cid --replace --rm --cgroups=split --network systemd-app --sdnotify=healthy -d -v systemd-app-db:/var/lib/postgresql/data --env POSTGRES_DB=app --env POSTGRES_USER=app --secret app-db-mdp,type=env,target=POSTGRES_PASSWORD --health-cmd "pg_isready -U app -d app" --health-interval 5s docker.io/library/postgres:17-alpine
```

Le service généré contient aussi les **dépendances** : `app-db.service` a `Requires=` (et `After=`) sur `app-network.service` et `app-db-volume.service`, qui créent le réseau et le volume. Ceux-ci sont nommés `systemd-app` et `systemd-app-db`.

```bash
systemctl --user start app-db.service          # attend que le conteneur soit sain (Notify=healthy)
systemctl --user status app-db.service --no-pager | head -9
```

```
● app-db.service - Base PostgreSQL (Quadlet)
     Loaded: loaded (/home/vagrant/.config/containers/systemd/app-db.container; generated)
     Active: active (running) since Mon 2026-12-14 12:28:56 UTC; 7ms ago
   Main PID: 7424 (conmon)
      Tasks: 7 (limit: 2300)
     Memory: 96.6M (peak: 121.4M)
        CPU: 687ms
     CGroup: /user.slice/user-1000.slice/user@1000.service/app.slice/app-db.service
             ├─libpod-payload-a3d7535de5ba…
```

```bash
podman network ls --format '{{.Name}}' | grep systemd; podman volume ls --format '{{.Name}}'
journalctl --user -u app-db.service --no-pager -o cat | tail -2
```

```
systemd-app
systemd-app-db
2026-12-14 12:28:51.526 UTC [1] LOG:  database system is ready to accept connections
Started app-db.service - Base PostgreSQL (Quadlet).
```

**Supervision par systemd** : si le conteneur meurt, systemd le relance (`Restart=always`) et compte les redémarrages.

```bash
podman kill app-db
sleep 8
systemctl --user is-active app-db.service; systemctl --user show app-db.service -p NRestarts
```

```
active
NRestarts=1
```

> ⚠️ `systemctl --user enable app-db.service` est **refusé** (*Unit … is transient or generated*) : un service généré ne s'active pas. C'est la section **`[Install]`** du fichier Quadlet qui joue ce rôle : `WantedBy=default.target` suffit pour qu'il démarre avec la session de l'utilisateur. Sans `[Install]`, le service ne démarre qu'à la main.

**Un pod en Quadlet** : un fichier `.pod` et des `.container` qui y font référence.

```ini
# outils.pod
[Pod]
PodName=outils
PublishPort=8086:80

# outils-web.container
[Container]
Image=docker.io/library/nginx:1.28-alpine
Pod=outils.pod
```

`systemctl --user start outils-pod.service` démarre le pod et tous ses conteneurs.

**Un manifeste Kubernetes en Quadlet** : le fichier `.kube` pointe vers un YAML, rejoué par `podman kube play` à chaque démarrage. C'est le pont le plus direct entre le YAML de Kubernetes et un service sur un serveur sans cluster :

```ini
# ~/.config/containers/systemd/web.kube
[Unit]
Description=Pod web décrit en YAML Kubernetes (Quadlet .kube)

[Kube]
Yaml=%h/demos/04/web.yaml

[Install]
WantedBy=default.target
```

```
ExecStart=/usr/bin/podman kube play --replace --service-container=true %h/demos/04/web.yaml
ExecStopPost=/usr/bin/podman kube down %h/demos/04/web.yaml
```

> 💡 `%h` est le répertoire personnel de l'utilisateur (spécificateur systemd). Le *service container* (`<id>-service`, visible dans `podman ps`) est un conteneur témoin que systemd surveille pour l'ensemble du pod.

> 💡 **Et `podman generate systemd` ?** C'était la méthode avant Quadlet : générer une unité systemd **figée** à partir d'un conteneur existant. Elle est **dépréciée** (« *DEPRECATED command: It is recommended to use Quadlets* ») : préférez Quadlet, dont le fichier source reste court, lisible et versionnable.

### 4.3.2. Services rootless et *linger*

Les services `systemctl --user` tournent dans l'**instance systemd de l'utilisateur**, qui démarre à sa première connexion et **s'arrête** à sa dernière déconnexion… emportant les conteneurs. Pour un serveur, il faut que cette instance démarre **au boot** et survive aux déconnexions : c'est la **persistance de session** (*linger*).

```bash
sudo loginctl enable-linger vagrant          # déjà fait dans le labo
loginctl show-user vagrant -p Linger
ls /var/lib/systemd/linger
```

```
Linger=yes
vagrant
```

Vérification après un redémarrage de `node1` (avec `web.kube` installé, **sans** se connecter) :

```bash
systemctl --user is-active web.service
systemctl --user show web.service -p ActiveEnterTimestamp
```

```
active
ActiveEnterTimestamp=Mon 2026-12-14 12:32:04 UTC
```

| Sans *linger* | Avec *linger* |
|---|---|
| Services utilisateur démarrés à la connexion SSH | Démarrés au **boot** |
| Arrêtés à la déconnexion | Restent actifs |

**Journaux** : en rootless comme en rootful, Podman envoie les journaux des conteneurs à **journald** (`podman info --format '{{.Host.LogDriver}}'` → `journald`). Ils sont lisibles de deux façons :

```bash
podman logs app-db                                   # par conteneur
journalctl --user -u app-db.service                  # par service (avec les messages de systemd)
journalctl --user CONTAINER_NAME=app-db -o cat       # par champ journald
```

> 📌 **À retenir** : « pas de démon » ne veut pas dire « pas de supervision ». C'est **systemd**, déjà présent sur toutes les distributions, qui joue le rôle du démon Docker : démarrage au boot, redémarrage, dépendances, journaux. Quadlet est la façon **recommandée** de faire tourner des conteneurs Podman en production.

### 4.3.3. Mises à jour automatiques (`podman auto-update`)

`podman auto-update` met à jour les conteneurs **gérés par systemd** dont l'image a changé :

| Politique (`AutoUpdate=`, ou label `io.containers.autoupdate`) | Compare l'image locale avec… |
|---|---|
| `registry` | Le **registre** : l'étiquette (ex. `:prod`) pointe-t-elle vers un nouveau digest ? |
| `local` | Une image **locale** plus récente portant le même nom (après un `podman build` ou `pull`) |

Le fonctionnement :

```
podman auto-update
  1. pour chaque conteneur avec la politique registry : digest du registre ≠ digest local ?
  2. podman pull de la nouvelle image
  3. systemctl --user restart du service (via le label PODMAN_SYSTEMD_UNIT)
  4. le service redémarre-t-il correctement ?
       ├── oui ──▶ « true »
       └── non ──▶ retour à l'ancienne image, redémarrage : « rolled back »
```

Le **retour arrière** (*rollback*, actif par défaut) n'est fiable que si systemd sait **détecter** l'échec : `Notify=healthy` et un contrôle de santé, pour qu'un conteneur démarré mais défaillant fasse échouer le démarrage du service.

```ini
# ~/.config/containers/systemd/web.container
[Container]
ContainerName=web
Image=cp1:5000/demo-web:prod
PublishPort=8085:80
AutoUpdate=registry
HealthCmd=wget -qO /dev/null http://127.0.0.1/
HealthInterval=5s
Notify=healthy
```

```bash
podman auto-update --dry-run      # que ferait-il ?
podman auto-update                # le faire
```

Version 1.29 publiée sous l'étiquette `prod` :

```
            UNIT         CONTAINER           IMAGE                  POLICY      UPDATED
            web.service  7699c47dd9f4 (web)  cp1:5000/demo-web:prod  registry    true
```

Version **cassée** publiée sous la même étiquette (nginx sans site : contrôle de santé en échec) :

```
            UNIT         CONTAINER           IMAGE                  POLICY      UPDATED
            web.service  343fceed07cd (web)  cp1:5000/demo-web:prod  registry    rolled back
```

Le service continue de tourner avec l'ancienne image, toujours saine.

**Planification** : Podman fournit un minuteur systemd, **désactivé** par défaut, qui lance `podman auto-update` chaque jour (avec un délai aléatoire de 15 minutes) :

```bash
systemctl --user enable --now podman-auto-update.timer
systemctl --user cat podman-auto-update.timer | grep -E 'OnCalendar|Randomized'
```

```
OnCalendar=daily
RandomizedDelaySec=900
```

> ⚠️ **Pour un pod `.kube`**, la clé `AutoUpdate=web:registry` de Quadlet produit, en Podman 5.4, une annotation **invalide** (`invalid auto-update policy "web:registry"`). Déclarez la politique dans le YAML, sous forme d'annotation du pod : `io.containers.autoupdate/web: registry` (`web` = nom du conteneur). La mise à jour **redémarre tout le pod**.

> 💡 L'auto-update suppose une étiquette **mobile** (`:prod`, `:1`, `:stable`) que l'équipe déplace d'une version à l'autre. Avec une étiquette **immuable** (`:1.0.0`, ou un digest), il n'y a jamais rien à mettre à jour : on modifie alors le fichier Quadlet (démarche GitOps). Dans Kubernetes, c'est le rôle du **rolling update** d'un Deployment (chapitre 8).

---

## 4.4. Docker ou Podman ?

### 4.4.1. Différences de comportement à connaître

Images et Containerfile sont portables de l'un à l'autre (OCI), mais quelques comportements diffèrent et surprennent :

| Sujet | Docker | Podman |
|---|---|---|
| **Architecture** | Démon permanent (root) | Sans démon, `conmon` par conteneur |
| **Privilèges** | Root (groupe `docker` = root) | **Rootless** par défaut |
| **Démarrage au boot** | Le démon relance (`restart: always`) | **systemd / Quadlet** (+ *linger* en rootless) |
| **Pods** | Pas de notion native | **Natifs** (`podman pod`, conteneur infra) |
| **Manifestes Kubernetes** | Non | **`podman kube play` / `generate`**, Quadlet `.kube` |
| **Mises à jour** | Outils tiers (Watchtower) | `podman auto-update` intégré, avec retour arrière |
| **Compose** | `docker compose` natif | Délégué (`docker-compose` via socket, `podman-compose`) |
| **Réseau** | Pont du noyau, iptables | netavark / aardvark-dns ; `pasta` en rootless |
| **Ports < 1024 (rootless)** | — (démon root) | Interdits sans réglage (`sysctl`) |
| **Noms d'images** | `docker.io` implicite | Selon `registries.conf` : noms complets recommandés |
| **`HEALTHCHECK`** | Toujours pris en compte | Seulement au format **docker** (`--format docker`) |

> ⚠️ Le piège le plus courant : un conteneur Docker en `restart: always` **revient au reboot** parce que le démon le relance. L'équivalent Podman rootless **ne revient pas** tout seul : il faut une unité **Quadlet** avec `[Install]`, et le *linger*. « Pas de démon » signifie « c'est systemd qui prend le relais ».

### 4.4.2. Critères de choix

Les deux sont des moteurs OCI matures ; le choix dépend du contexte, pas d'une supériorité absolue.

| Choisissez **Podman** si… | Choisissez **Docker** si… |
|---|---|
| La **sécurité** (rootless, pas de démon root) est prioritaire | Votre équipe et vos outils sont déjà **tout Docker** (Compose, Desktop, CI) |
| Vous êtes sur **RHEL / Fedora** (Podman y est natif et supporté) | Vous dépendez de **Docker Desktop** ou de son écosystème d'extensions |
| Vous voulez une **intégration systemd** propre (Quadlet, journald, auto-update) | Vous voulez le **chemin le plus balisé** et le plus documenté pour débuter |
| Vous préparez **Kubernetes** (pods, `kube play`, YAML commun) | Vous utilisez des outils qui exigent l'API Docker **complète** |
| Vous voulez éviter la **licence** de Docker Desktop en entreprise | |

> 📌 **À retenir** : le choix n'enferme pas. Les images sont **OCI**, les deux moteurs **coexistent** sur une machine, et Docker a réduit l'écart (mode rootless, magasin containerd). Podman reste devant sur l'absence de démon, le rootless par défaut, les pods et l'intégration systemd et Kubernetes. Et en production à grande échelle, ni l'un ni l'autre n'orchestre : c'est le rôle de **Kubernetes**, objet de la suite de cette formation.

---

## Résumé

| Notion | À retenir |
|---|---|
| Pod | Groupe de conteneurs partageant réseau, UTS, IPC ; un conteneur **infra** (`catatonit`) détient les namespaces |
| Dans un pod | `localhost` entre conteneurs, ports publiés **à la création**, pas deux fois le même port |
| `kube generate` | Pod/conteneurs → YAML Kubernetes ; `-s` ajoute un Service NodePort. **Secrets et santé non exportés** : YAML à relire |
| `kube play` | YAML → pod Podman : Secret → secret, PVC → volume, sondes → santé, limites → cgroups. **Service ignoré**, 1 réplique |
| `kube down` | Supprime pods et secrets, **garde** les volumes (`--force` pour les supprimer) |
| Quadlet | Fichiers `.container`, `.volume`, `.network`, `.pod`, `.kube` → services systemd, après `daemon-reload` |
| `[Install]` | `WantedBy=default.target` : démarrage automatique (pas de `systemctl enable` sur un service généré) |
| *Linger* | `loginctl enable-linger` : services rootless au boot, sans session |
| Journaux | journald : `podman logs`, `journalctl --user -u service` |
| `auto-update` | Politique `registry` ou `local` ; retour arrière si le service ne redémarre pas sain (`Notify=healthy`) ; minuteur `podman-auto-update.timer` |
| Docker ou Podman | Portabilité OCI ; Podman pour rootless/systemd/Kubernetes, Docker pour l'écosystème établi |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Pod** | Groupe de conteneurs partageant certains namespaces (réseau d'abord), unité commune à Podman et Kubernetes |
| **Conteneur *infra*** | Conteneur minimal (`catatonit`) qui détient les namespaces d'un pod ; équivalent du *pause* de Kubernetes |
| **`catatonit`** | Petit processus *init* qui ne fait qu'attendre et récolter les processus orphelins |
| **`podman kube generate`** | Exporte des pods ou conteneurs Podman en manifeste Kubernetes |
| **`podman kube play` / `down`** | Exécute / défait un manifeste Kubernetes avec Podman, sans cluster |
| **Quadlet** | Générateur systemd qui transforme des fichiers `.container`, `.pod`, `.kube`… en services |
| **Unité générée** | Service systemd produit par un générateur (Quadlet) à chaque `daemon-reload` ; ne s'active pas avec `enable` |
| ***Linger*** | Persistance de l'instance systemd d'un utilisateur : ses services démarrent au boot |
| **journald** | Service de journalisation de systemd, destination par défaut des journaux Podman |
| **`podman auto-update`** | Met à jour les conteneurs gérés par systemd dont l'image a changé, avec retour arrière |
| **Étiquette mobile** | Étiquette d'image déplacée d'une version à l'autre (`:prod`, `:1`), à l'opposé d'une étiquette immuable |
| **`Notify=healthy`** | Clé Quadlet : le service n'est considéré démarré qu'une fois le contrôle de santé réussi |

---

## Travaux pratiques

> Sur **`node1`**, en tant que `vagrant`. Solutions : [Exercices/04_PodsEtSystemd.md](Exercices/04_PodsEtSystemd.md).

### TP 1 — Pod `livre-dor` → YAML Kubernetes (TP 4.1)

1. Créez un pod `livre-dor` qui publie le port **8083** vers le port 5000, et lancez-y l'image `cp1:5000/livre-dor:1.0` (titre au choix avec `APP_TITLE`). Testez depuis l'hôte.
2. Depuis un second conteneur `alpine:3.22` du même pod, interrogez l'application avec `wget`. Quelle adresse utilisez-vous ? Essayez `localhost` puis `127.0.0.1` : que se passe-t-il ? Pourquoi ?
3. Générez le manifeste Kubernetes du pod dans `~/tp4/livre-dor.yaml`, une fois **sans** et une fois **avec** `-s`. Quelles différences ?
4. Supprimez le pod et rejouez chacun des deux manifestes avec `podman kube play`. L'application est-elle joignable sur le port 8083 dans les deux cas ? Pourquoi ?
5. **Conservez** `livre-dor.yaml` (version avec Service) : il sera appliqué sur le cluster k3s au chapitre 6.

### TP 2 — `kube play` d'un manifeste Kubernetes

1. Lisez `~/demos/04/app.yaml`. Avant de le jouer, prévoyez ce que Podman va créer pour chaque objet.
2. Jouez-le. Vérifiez vos prévisions : pods, conteneurs, secrets, volumes, ports, limites, contrôle de santé.
3. Créez une table dans la base (`podman exec … psql -U app -d app -c 'create table t(x int)'`), faites `kube down` puis `kube play`. La table existe-t-elle toujours ? Recommencez avec `kube down --force`.

### TP 3 — Un service Quadlet (TP 4.2)

1. Écrivez un fichier Quadlet `notes.container` qui lance `docker.io/library/nginx:1.28-alpine` sur le port **8087**, avec un dossier `~/notes-site` monté en lecture seule comme site, un contrôle de santé et `Notify=healthy`. Démarrez-le, testez-le.
2. Retrouvez la commande `podman run` générée. Quel est le nom du conteneur ? Pourquoi ?
3. Tuez le conteneur avec `podman kill`. Que se passe-t-il ? Combien de redémarrages systemd a-t-il comptés ?
4. Essayez `systemctl --user enable notes.service`. Pourquoi est-ce refusé ? Comment le service démarrera-t-il au boot ?
5. Redémarrez `node1` (`sudo reboot`), reconnectez-vous et vérifiez que le service est actif, et depuis quand. Que se passerait-il sans *linger* ?
6. Affichez les journaux du service de deux façons différentes.

### TP 4 — Mise à jour automatique

1. Publiez `nginx:1.28-alpine` dans le registre sous `cp1:5000/<votre-prénom>-web:prod`, et adaptez `notes.container` pour utiliser cette image avec `AutoUpdate=registry`.
2. Publiez `nginx:1.29-alpine` sous la même étiquette. Que dit `podman auto-update --dry-run` ? Lancez la mise à jour et vérifiez la version de nginx (`curl -sI`).
3. Publiez sous la même étiquette une image construite avec `~/demos/04/Containerfile.cassee`. Lancez la mise à jour. Que se passe-t-il ? Que se serait-il passé sans contrôle de santé ni `Notify=healthy` ?
4. Comment ces mises à jour se feraient-elles toutes seules, chaque nuit ?

### Exercice d'application

> **[Boutique, saison 2](exercices/04_PodsSystemd/boutique/README.md)** : la pile 3 tiers du chapitre 3 dans un pod, exportée en YAML Kubernetes, corrigée (secret, sondes), rejouée avec `kube play`, puis installée comme service Quadlet qui démarre au boot et se met à jour tout seul. Corrigé : [exercices/solutions/04_PodsSystemd/boutique/](exercices/solutions/04_PodsSystemd/boutique/README.md).

---

➡️ **Chapitre suivant** : [5. Architecture Kubernetes](05_ArchitectureKubernetes.md)
