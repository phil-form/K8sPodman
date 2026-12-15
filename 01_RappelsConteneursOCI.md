# Chapitre 1 — Rappels : conteneurs et standards OCI

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - rappeler ce qu'est un conteneur : un **processus** isolé par les **namespaces** et limité par les **cgroups v2** ;
> - observer un conteneur depuis l'hôte (PID, namespaces, cgroup, correspondance des UID) ;
> - citer les trois spécifications de l'**OCI** (*Open Container Initiative*) et expliquer ce qu'elles garantissent ;
> - décrire l'anatomie d'une image OCI : **index**, **manifeste**, **configuration**, **couches** ;
> - lancer un conteneur **sans moteur**, à partir d'un *bundle* OCI et d'un runtime bas niveau (`crun`) ;
> - situer Docker, Podman, containerd, CRI-O, `runc` et `crun` dans la pile d'exécution ;
> - expliquer comment Kubernetes lance un conteneur via la **CRI**, et pourquoi une image construite avec Docker ou Podman y tourne sans modification.

> 💡 Prérequis : la formation **Docker — Base** (chapitres 1 et 2 : namespaces, cgroups, architecture de Docker). Ce chapitre en reprend l'essentiel sous l'angle qui nous intéresse ici : **ce qui ne dépend pas de Docker**. Toutes les commandes se lancent sur **`cp1`** (`vagrant ssh cp1`), en tant qu'utilisateur `vagrant`, avec **Podman rootless** ; les équivalents Docker sont indiqués quand ils diffèrent.

---

## Sommaire

- [Pourquoi ce chapitre ?](#pourquoi-ce-chapitre-)
- [1.1. Un conteneur est un processus](#11-un-conteneur-est-un-processus)
  - [1.1.1. Isolation : les namespaces](#111-isolation--les-namespaces)
  - [1.1.2. Limitation : les cgroups v2](#112-limitation--les-cgroups-v2)
  - [1.1.3. Observer un conteneur depuis l'hôte](#113-observer-un-conteneur-depuis-lhôte)
- [1.2. Les standards OCI](#12-les-standards-oci)
  - [1.2.1. L'Open Container Initiative et ses trois spécifications](#121-lopen-container-initiative-et-ses-trois-spécifications)
  - [1.2.2. Anatomie d'une image : index, manifeste, configuration, couches](#122-anatomie-dune-image--index-manifeste-configuration-couches)
  - [1.2.3. Le bundle OCI et les runtimes bas niveau](#123-le-bundle-oci-et-les-runtimes-bas-niveau-runc-crun)
- [1.3. Des moteurs aux orchestrateurs](#13-des-moteurs-aux-orchestrateurs)
  - [1.3.1. La pile d'exécution : outil, moteur, runtime](#131-la-pile-dexécution--outil-moteur-runtime)
  - [1.3.2. Docker, Podman, containerd, CRI-O](#132-docker-podman-containerd-cri-o)
  - [1.3.3. La CRI : comment Kubernetes lance des conteneurs](#133-la-cri--comment-kubernetes-lance-des-conteneurs)
  - [1.3.4. Une image, plusieurs moteurs](#134-une-image-plusieurs-moteurs)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Pourquoi ce chapitre ?

Pendant la formation Docker, « conteneur » et « Docker » se confondaient presque : on construisait avec `docker build`, on lançait avec `docker run`, et Docker s'occupait de tout. Cette formation change de point de vue : nous allons utiliser **Podman**, puis **Kubernetes**, qui n'utilise **pas** Docker.

Pour que ce changement soit naturel, il faut séparer deux choses :

| Ce qui est **standard** (partagé par tous les outils) | Ce qui est **propre à un outil** |
|---|---|
| Les mécanismes du noyau : namespaces, cgroups, capabilities, seccomp | La ligne de commande (`docker`, `podman`, `kubectl`…) |
| Le **format des images** (OCI) | L'architecture : démon ou pas, rootless ou pas |
| Le **protocole des registres** (OCI) | La gestion du réseau, des volumes, des journaux |
| Le **format d'exécution** d'un conteneur (*bundle* OCI) et les runtimes `runc` / `crun` | L'orchestration : Compose, pods, Kubernetes |

> 📌 **À retenir** : ce que vous avez appris sur les images et les conteneurs reste vrai. Une image construite avec Docker tourne avec Podman et sur Kubernetes, **sans conversion**, parce que tous ces outils respectent les mêmes standards : ceux de l'**OCI**.

---

## 1.1. Un conteneur est un processus

Un conteneur n'est **pas** une petite machine virtuelle : c'est un **processus Linux ordinaire** de l'hôte, à qui le noyau donne une **vue restreinte** du système (namespaces) et un **budget de ressources** (cgroups). Il n'a pas de noyau à lui : il **partage celui de l'hôte**.

```
┌──────────────────────────── Hôte (cp1) ─────────────────────────────┐
│                                                                     │
│   processus ordinaires        processus « conteneurisés »           │
│   ┌──────┐ ┌──────┐           ┌─────────────────┐ ┌───────────────┐ │
│   │ sshd │ │ bash │           │ sleep 1000      │ │ nginx         │ │
│   └──────┘ └──────┘           │ namespaces : ✔  │ │ namespaces : ✔│ │
│                               │ cgroup : 64 Mo  │ │ cgroup : 0,5  │ │
│                               └─────────────────┘ └───────────────┘ │
│ ─────────────────────────────────────────────────────────────────── │
│                    UN SEUL noyau Linux (6.12)                       │
└─────────────────────────────────────────────────────────────────────┘
```

### 1.1.1. Isolation : les namespaces

Un **namespace** donne à un groupe de processus **sa propre instance** d'une ressource globale du système. Le processus « voit » sa propre liste de processus, ses propres interfaces réseau, son propre nom d'hôte… sans savoir qu'il en existe d'autres.

| Namespace | Isole | Effet dans un conteneur |
|---|---|---|
| **mnt** | Les points de montage | Le conteneur a sa propre arborescence `/`, issue de l'image. |
| **uts** | Le nom d'hôte | Le conteneur a son propre `hostname`. |
| **ipc** | La mémoire partagée, les files de messages | Pas d'IPC avec les processus de l'hôte. |
| **pid** | La numérotation des processus | Le processus principal a le **PID 1** ; ceux de l'hôte sont invisibles. |
| **net** | Interfaces, adresses, routes, ports, pare-feu | Le conteneur a sa propre interface et sa propre adresse IP. |
| **user** | Les UID et GID | **root** dans le conteneur peut être un utilisateur **ordinaire** sur l'hôte : c'est la base du **rootless** (chapitre 2). |
| **cgroup** | La vue de la hiérarchie des cgroups | Le conteneur ne voit que son propre cgroup. |
| **time** | Les horloges « depuis le démarrage » | Rarement isolé (partagé avec l'hôte par Podman comme par Docker 28 et antérieur). |

> 💡 Le namespace **user** n'était utilisé par Docker que dans des configurations particulières (*userns-remap*, mode rootless). Avec **Podman rootless**, il est utilisé **systématiquement** : c'est la grande différence d'architecture que détaille le chapitre 2.

> 💡 **Kubernetes** joue avec ces namespaces de façon plus fine : les conteneurs d'un même **pod** **partagent** les namespaces **net**, **ipc** et **uts**, ce qui leur permet de se joindre par `localhost`. Les pods Podman du chapitre 4 reproduisent exactement ce comportement.

### 1.1.2. Limitation : les cgroups v2

Les **cgroups** (*control groups*) regroupent des processus pour **limiter**, **mesurer** et **prioriser** leur consommation de ressources. Sans eux, un conteneur pourrait consommer toute la mémoire de l'hôte.

Toutes les distributions récentes (Debian 11+, Ubuntu 21.10+, RHEL 9+) utilisent les **cgroups v2** : une **hiérarchie unique** sous `/sys/fs/cgroup`, gérée par **systemd**.

```bash
# Version des cgroups : cgroup2fs → v2, tmpfs → v1
stat -fc %T /sys/fs/cgroup
```

```
cgroup2fs
```

| Contrôleur | Ressource | Option Podman / Docker | Fichier du cgroup | Équivalent Kubernetes (chapitre 8) |
|---|---|---|---|---|
| **memory** | Mémoire | `--memory 64m` | `memory.max` | `resources.limits.memory` |
| **cpu** | Temps CPU | `--cpus 0.5` | `cpu.max` (quota, période) | `resources.limits.cpu` |
| **pids** | Nombre de processus | `--pids-limit 50` | `pids.max` | (paramètre du kubelet) |
| **io** | Débit disque | `--device-read-bps`… | `io.max` | — |

> ⚠️ **Rootless et délégation** : un utilisateur ordinaire ne peut limiter que les contrôleurs que systemd lui **délègue**. Sur Debian 13, ce sont `cpu`, `memory` et `pids` (fichier `cgroup.controllers` de `user@1000.service`) : les limites d'E/S disque (`io`) ne sont **pas** disponibles en rootless sans configuration supplémentaire.

```bash
cat /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/cgroup.controllers
```

```
cpu memory pids
```

### 1.1.3. Observer un conteneur depuis l'hôte

Lançons un conteneur et regardons-le **depuis l'hôte**, avec les outils standard de Linux.

```bash
# Un conteneur rootless qui ne fait que dormir
podman run -d --name demo alpine:3.22 sleep 1000

# Son PID sur l'hôte (même commande avec docker inspect)
P=$(podman inspect --format '{{.State.Pid}}' demo)
ps -o pid,ppid,user,cmd -p $P
```

```
    PID    PPID USER     CMD
  17965   17963 vagrant  sleep 1000
```

Trois constats :

- le conteneur est un **simple processus** `sleep`, visible dans la liste des processus de l'hôte ;
- il appartient à l'utilisateur **`vagrant`**, pas à root : c'est un conteneur **rootless** ;
- son parent (PPID `17963`) n'est **pas** un démon : c'est un petit processus **`conmon`** (*container monitor*), lancé par Podman pour surveiller **ce** conteneur (chapitre 2).

```bash
ps -o pid,user,comm -p $(ps -o ppid= -p $P)
```

```
    PID USER     COMMAND
  17963 vagrant  conmon
```

> 💡 Avec Docker, le parent serait `containerd-shim-runc-v2`, enfant du démon `containerd`, lui-même piloté par le démon `dockerd`, tous exécutés en **root**.

**Les namespaces du conteneur** : chaque namespace porte un identifiant. Deux processus dans le même namespace affichent le même identifiant.

```bash
# Namespaces du shell courant (l'hôte) puis du conteneur
ls -l /proc/$$/ns | awk '{print $9, $11}'
ls -l /proc/$P/ns | awk '{print $9, $11}'
```

| Namespace | Shell de l'hôte | Conteneur `demo` | Isolé ? |
|---|---|---|---|
| cgroup | `4026531835` | `4026532766` | oui |
| ipc | `4026531839` | `4026532764` | oui |
| mnt | `4026531841` | `4026532762` | oui |
| net | `4026531840` | `4026532687` | oui |
| pid | `4026531836` | `4026532765` | oui |
| time | `4026531834` | `4026531834` | **non** (partagé) |
| user | `4026531837` | `4026532658` | **oui** (rootless) |
| uts | `4026531838` | `4026532763` | oui |

**Son cgroup** : le chemin montre que le conteneur est rangé par systemd **dans la session de l'utilisateur** `vagrant` (`user@1000.service`), et non dans `system.slice` comme un conteneur Docker.

```bash
cat /proc/$P/cgroup
```

```
0::/user.slice/user-1000.slice/user@1000.service/user.slice/libpod-e0579359afa5….scope/container
```

**La correspondance des UID** (`uid_map`) : le namespace **user** traduit les UID du conteneur en UID de l'hôte.

```bash
cat /proc/$P/uid_map
```

```
         0       1000          1
         1     100000      65536
```

| UID dans le conteneur | UID sur l'hôte | Nombre |
|---|---|---|
| `0` (root) | `1000` (vagrant) | 1 |
| `1` à `65536` | `100000` à `165535` (plage de `/etc/subuid`) | 65 536 |

> 📌 **À retenir** : dans un conteneur rootless, **root n'est root que dans le conteneur**. Sur l'hôte, ce processus a exactement les droits de `vagrant`. Le chapitre 2 détaille ce mécanisme.

**Une limite de ressources, vue du noyau** :

```bash
podman run -d --name lim --memory 64m --cpus 0.5 --pids-limit 50 alpine:3.22 sleep 300
P=$(podman inspect -f '{{.State.Pid}}' lim)
CG=/sys/fs/cgroup$(cut -d: -f3 /proc/$P/cgroup)    # dossier du cgroup du conteneur
cat $CG/memory.max $CG/cpu.max $CG/pids.max
```

```
67108864
50000 100000
50
```

- `memory.max` : 64 Mio = 67 108 864 octets ;
- `cpu.max` : 50 000 µs de CPU par période de 100 000 µs, soit **0,5 CPU** ;
- `pids.max` : 50 processus au plus.

Quand la limite mémoire est dépassée, le noyau tue le processus (**OOM killer**) : code de sortie **137** (128 + signal 9).

```bash
podman run --name oom --memory 32m alpine:3.22 sh -c 'x=a; while true; do x=$x$x; done'
echo "code=$?"
podman inspect -f '{{.State.OOMKilled}} {{.State.ExitCode}}' oom
```

```
code=137
true 137
```

> 💡 Vous retrouverez ce même `OOMKilled` dans Kubernetes (`kubectl describe pod`, chapitre 10) : c'est **le même mécanisme du noyau**, déclenché par la même limite de cgroup, posée cette fois par le kubelet.

```bash
# Nettoyage
podman rm -f -t 0 demo lim oom
```

---

## 1.2. Les standards OCI

### 1.2.1. L'Open Container Initiative et ses trois spécifications

En 2015, Docker domine le marché, mais son format d'image et son runtime sont **propriétaires de fait**. Pour éviter une fragmentation (CoreOS lançait alors son propre format, *appc*), Docker, CoreOS, Google, Red Hat, Microsoft et d'autres fondent l'**OCI** (*Open Container Initiative*), sous l'égide de la Linux Foundation. Docker y **donne** son format d'image et son runtime, **`runc`**.

L'OCI publie trois spécifications :

| Spécification | Ce qu'elle définit | Version 1.0 | Qui l'utilise |
|---|---|---|---|
| **image-spec** | Le **format d'une image** : index, manifeste, configuration, couches | 2017 | Tous les outils de construction (`docker build`, `podman build`, Buildah, Kaniko…) |
| **runtime-spec** | Comment **exécuter** un conteneur : le *bundle* (`config.json` + `rootfs`) et son cycle de vie (`create`, `start`, `kill`, `delete`) | 2017 | Les runtimes bas niveau : `runc`, `crun`, `youki`, gVisor, Kata Containers |
| **distribution-spec** | L'**API HTTP des registres** : pousser, tirer, lister des images | 2021 | Docker Hub, Quay, GHCR, Harbor, GitLab, le registre `cp1:5000` du labo |

```
  construction             stockage / transport            exécution
┌──────────────┐  push  ┌────────────────────┐  pull  ┌────────────────────┐
│ podman build │ ─────► │      registre      │ ─────► │ Podman, containerd,│
│ docker build │        │ (distribution-spec)│        │ CRI-O → runc / crun│
│ buildah      │        └────────────────────┘        │  (runtime-spec)    │
└──────────────┘                                      └────────────────────┘
        └──────────────── image au format OCI (image-spec) ───────────────┘
```

> 📌 **À retenir** : grâce à l'OCI, **chaque étape est interchangeable**. On peut construire avec Podman, stocker dans Harbor et exécuter avec Kubernetes : chaque outil ne connaît que les standards, pas les autres outils.

> 💡 **Format Docker et format OCI** : le format historique de Docker (*Docker Image Manifest V2, Schema 2*) est le **précurseur** du format OCI, presque identique. Tous les outils actuels lisent les deux. Depuis BuildKit et Docker 29, Docker produit des images au format **OCI** par défaut ; Podman et Buildah aussi.

### 1.2.2. Anatomie d'une image : index, manifeste, configuration, couches

Une image OCI n'est pas un fichier unique : c'est un ensemble de **blobs** (fichiers) **adressés par leur contenu**. Chaque blob est désigné par son **digest**, l'empreinte SHA-256 de son contenu. Modifier un seul octet change le digest : l'image est donc **infalsifiable** et **dédupliquée** (deux images qui partagent une couche ne la stockent qu'une fois).

```
                 ┌───────────────────────────────┐
  alpine:3.22 ──►│ INDEX (image multi-plateforme)│  application/vnd.oci.image.index.v1+json
                 │  amd64 → sha256:9db2…         │
                 │  arm64 → sha256:…             │
                 │  arm/v7 → sha256:…            │
                 └──────────────┬────────────────┘
                                │ (on choisit la plateforme de l'hôte)
                 ┌──────────────▼────────────────┐
                 │ MANIFESTE (linux/amd64)       │  application/vnd.oci.image.manifest.v1+json
                 │  config  → sha256:812e…       │
                 │  layers  → [sha256:710f…]     │
                 └──────┬──────────────┬─────────┘
              ┌─────────▼───────┐  ┌───▼────────────────────────┐
              │ CONFIGURATION   │  │ COUCHE(S)                  │
              │ Env, Cmd,       │  │ archive tar.gz d'un        │
              │ WorkingDir,     │  │ système de fichiers        │
              │ User, historique│  │ (3,8 Mo pour alpine)       │
              └─────────────────┘  └────────────────────────────┘
```

| Élément | Contenu | Rôle |
|---|---|---|
| **Index** (*image index*, ex-*manifest list*) | Une liste de manifestes, un par **plateforme** (`linux/amd64`, `linux/arm64`…) | Permet à `alpine:3.22` de fonctionner sur un PC comme sur un Raspberry Pi |
| **Manifeste** (*manifest*) | Le digest de la configuration et la liste ordonnée des couches | Décrit **une** image pour **une** plateforme |
| **Configuration** (*config*) | Variables d'environnement, commande (`Cmd`, `Entrypoint`), utilisateur, répertoire de travail, ports, historique | Tout ce qui ne relève pas des fichiers ; son digest est l'**identifiant de l'image** (*image ID*) |
| **Couches** (*layers*) | Archives `tar` (souvent compressées en gzip ou zstd) | Le système de fichiers, empilé couche par couche (OverlayFS) |

**Skopeo** (présenté au chapitre 3) inspecte une image **dans le registre**, sans la télécharger :

```bash
# Résumé
skopeo inspect --format '{{.Name}} {{.Architecture}} {{.Os}} couches={{len .Layers}}' \
  docker://docker.io/library/alpine:3.22

# L'index brut, tel que le registre le renvoie
skopeo inspect --raw docker://docker.io/library/alpine:3.22 \
  | jq '{mediaType, manifests: [.manifests[] | {platform, digest: .digest[0:19]}]}'
```

```
docker.io/library/alpine amd64 linux couches=1
{
  "mediaType": "application/vnd.oci.image.index.v1+json",
  "manifests": [
    { "platform": { "architecture": "amd64", "os": "linux" },           "digest": "sha256:9db293488671" },
    { "platform": { "architecture": "unknown", "os": "unknown" },       "digest": "sha256:a1b39fea9314" },
    { "platform": { "architecture": "arm", "os": "linux", "variant": "v6" }, "digest": "sha256:75a73971e1c3" },
    …
```

> 💡 Les entrées `unknown/unknown` ne sont pas des images : ce sont des **attestations** (SBOM, provenance de la construction) attachées à chaque plateforme par BuildKit. Elles servent à la sécurité de la chaîne d'approvisionnement (chapitre 9).

**Une image, sur disque, au format OCI** : `skopeo copy` peut écrire une image dans un dossier au format *OCI layout*, ce qui permet de l'ouvrir et de tout voir.

```bash
cd ~/demos/01
skopeo copy docker://docker.io/library/alpine:3.22 oci:oci-alpine:3.22
tree oci-alpine
```

```
oci-alpine
├── blobs
│   └── sha256
│       ├── 710f3da1112f360bed5d2908205aeee86b9d04ecd471354cf7049a2f0bdb5c72
│       ├── 812e99317af7009fea987b5ad913e63f8494c2d6e596b59b6ac8b8f91f7766e8
│       └── 9db2934886712d877c932e07249c75a59e6ca27adfbccc05261987a17bef2d63
├── index.json
└── oci-layout
```

Seule la plateforme de l'hôte (`linux/amd64`) a été copiée : trois blobs, le **manifeste**, la **configuration** et l'unique **couche**. On les suit à partir de `index.json` :

```bash
jq . oci-alpine/index.json
```

```json
{
  "schemaVersion": 2,
  "manifests": [
    {
      "mediaType": "application/vnd.oci.image.manifest.v1+json",
      "digest": "sha256:9db2934886712d877c932e07249c75a59e6ca27adfbccc05261987a17bef2d63",
      "size": 1022,
      "annotations": { "org.opencontainers.image.ref.name": "3.22" }
    }
  ]
}
```

```bash
# Le manifeste
M=$(jq -r '.manifests[0].digest' oci-alpine/index.json | cut -d: -f2)
jq '{config, layers}' oci-alpine/blobs/sha256/$M
```

```json
{
  "config": {
    "mediaType": "application/vnd.oci.image.config.v1+json",
    "digest": "sha256:812e99317af7009fea987b5ad913e63f8494c2d6e596b59b6ac8b8f91f7766e8",
    "size": 611
  },
  "layers": [
    {
      "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip",
      "digest": "sha256:710f3da1112f360bed5d2908205aeee86b9d04ecd471354cf7049a2f0bdb5c72",
      "size": 3794375
    }
  ]
}
```

```bash
# La configuration
C=$(jq -r .config.digest oci-alpine/blobs/sha256/$M | cut -d: -f2)
jq '{architecture, os, config, history: [.history[].created_by]}' oci-alpine/blobs/sha256/$C
```

```json
{
  "architecture": "amd64",
  "os": "linux",
  "config": {
    "Env": ["PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"],
    "Cmd": ["/bin/sh"],
    "WorkingDir": "/"
  },
  "history": [
    "ADD alpine-minirootfs-3.22.8-x86_64.tar.gz / # buildkit",
    "CMD [\"/bin/sh\"]"
  ]
}
```

On reconnaît les instructions du Dockerfile : `ADD` a produit la **couche**, `CMD` n'a modifié que la **configuration**.

**Le digest est l'empreinte du contenu** : on peut le vérifier soi-même.

```bash
sha256sum oci-alpine/blobs/sha256/$M     # même valeur que le nom du fichier
```

```
9db2934886712d877c932e07249c75a59e6ca27adfbccc05261987a17bef2d63  oci-alpine/blobs/sha256/9db29348…
```

> 📌 **À retenir** : un **tag** (`alpine:3.22`) est une **étiquette mobile** qui peut pointer demain vers une autre image. Un **digest** (`alpine@sha256:…`) désigne **un contenu précis et immuable**. En production, et en particulier dans Kubernetes, épingler une image par son digest garantit que tous les nœuds exécutent exactement la même chose.

### 1.2.3. Le bundle OCI et les runtimes bas niveau (`runc`, `crun`)

Une image est faite pour être **transportée**. Pour l'**exécuter**, le moteur la transforme en **bundle** OCI : un dossier qui contient :

- **`rootfs/`** : le système de fichiers du conteneur (les couches de l'image, empilées) ;
- **`config.json`** : la description complète de l'exécution, au format de la *runtime-spec* : commande, variables, utilisateur, namespaces à créer, limites de cgroups, capabilities, montages…

Un **runtime bas niveau** lit ce bundle, demande au noyau de créer les namespaces et les cgroups, puis lance le processus. Il **ne sait rien** des images, des registres ni du réseau : c'est le rôle du moteur.

| Runtime | Langage | Origine | Utilisé par défaut par |
|---|---|---|---|
| **`runc`** | Go | Docker, donné à l'OCI (2015) : implémentation de référence | Docker, containerd, k3s |
| **`crun`** | C | Red Hat (2019) | **Podman** (Debian, Fedora, RHEL), CRI-O |
| `youki` | Rust | Communauté | — |
| `runsc` (gVisor), Kata Containers | Go / Rust | Google, OpenInfra | Isolation renforcée : noyau applicatif ou micro-VM |

> 💡 `crun` est plus petit et démarre plus vite que `runc` (pas de runtime Go à initialiser). Il gère aussi nativement des cas avancés du rootless et des cgroups v2. Pour l'utilisateur, les deux sont **interchangeables** : c'est tout l'intérêt de la *runtime-spec*.

```bash
# Le runtime utilisé par Podman sur le labo
podman info --format '{{.Host.OCIRuntime.Name}} {{.Host.OCIRuntime.Version}}' | head -1
```

```
crun crun version 1.21
```

**Lancer un conteneur sans moteur** : construisons nous-mêmes un bundle à partir de la couche de l'image `alpine` récupérée plus haut, et confions-le directement à `crun`.

```bash
cd ~/demos/01
mkdir -p bundle/rootfs

# 1. rootfs : on décompresse la couche de l'image (ici, une seule)
L=$(jq -r '.layers[0].digest' oci-alpine/blobs/sha256/$M | cut -d: -f2)
tar -xzf oci-alpine/blobs/sha256/$L -C bundle/rootfs
ls bundle/rootfs

# 2. config.json : crun génère une configuration par défaut (variante rootless)
cd bundle
crun spec --rootless
jq '{ociVersion, args: .process.args, root, hostname, namespaces: [.linux.namespaces[].type]}' config.json
```

```
bin  dev  etc  home  lib  media  mnt  opt  proc  root  run  sbin  srv  sys  tmp  usr  var
{
  "ociVersion": "1.0.0",
  "args": ["sh"],
  "root": { "path": "rootfs", "readonly": true },
  "hostname": "crun",
  "namespaces": ["pid", "network", "ipc", "uts", "user", "cgroup", "mount"]
}
```

On retrouve dans `config.json` **tout ce qu'un `podman run` ou un `docker run` décide pour vous** : les namespaces à créer, la racine en lecture seule, le nom d'hôte, la commande. Remplaçons la commande interactive `sh` par un script, puis exécutons :

```bash
# 3. Commande à exécuter (sans terminal)
jq '.process.terminal=false | .process.args=["sh","-c","echo PID=$$; hostname; id; cat /etc/alpine-release"]' \
  config.json > c.json && mv c.json config.json

# 4. Exécution par le runtime bas niveau, sans Podman ni Docker
crun run demo-oci
```

```
PID=1
crun
uid=0(root) gid=0(root)
3.22.8
```

Le processus a le **PID 1**, son propre nom d'hôte (`crun`), se croit **root**, et voit le système de fichiers d'Alpine : c'est un conteneur, lancé sans aucun moteur.

> 💡 Ce que `crun` **n'a pas fait** : télécharger l'image, empiler plusieurs couches avec OverlayFS, configurer le réseau (le conteneur n'a qu'une interface `lo`), publier des ports, collecter les journaux, redémarrer le conteneur. Tout cela, c'est le travail du **moteur** (Podman, containerd…).

```bash
# Nettoyage
cd ~/demos/01 && rm -rf bundle oci-alpine
```

---

## 1.3. Des moteurs aux orchestrateurs

### 1.3.1. La pile d'exécution : outil, moteur, runtime

Entre la commande que vous tapez et le processus isolé, il y a plusieurs couches. Les noms varient selon l'outil, mais l'organisation est toujours la même :

| Niveau | Rôle | Exemples |
|---|---|---|
| **Outil** (client, CLI) | Interface pour l'utilisateur | `docker`, `podman`, `nerdctl`, `kubectl` |
| **Orchestrateur** | Répartir des conteneurs sur **plusieurs** machines, maintenir l'état désiré | Kubernetes |
| **Moteur** (runtime de haut niveau) | Gérer les **images** (tirer, stocker, empiler), le réseau, les volumes, le cycle de vie, préparer le bundle | `dockerd` + containerd, **Podman** (bibliothèque *libpod*), **containerd**, **CRI-O** |
| **Runtime bas niveau** (runtime OCI) | Créer namespaces et cgroups, lancer le processus | `runc`, `crun` |
| **Noyau** | Fournir l'isolation | Linux : namespaces, cgroups, seccomp, LSM |

```
   Docker                 Podman                   Kubernetes (k3s)
┌───────────┐         ┌───────────┐             ┌──────────────┐
│  docker   │ CLI     │  podman   │ CLI         │   kubectl    │ CLI
└─────┬─────┘         │ (libpod)  │             └──────┬───────┘
      │ API REST      │           │                    │ API REST
┌─────▼─────┐         │           │             ┌──────▼───────┐
│  dockerd  │ démon   │           │             │  API server  │ plan de contrôle
└─────┬─────┘         │           │             └──────┬───────┘
┌─────▼─────┐         │           │             ┌──────▼───────┐
│containerd │ démon   │ fork/exec │ pas de démon│   kubelet    │ agent de nœud
└─────┬─────┘         │           │             └──────┬───────┘
      │               │           │                    │ CRI (gRPC)
      │               │           │             ┌──────▼───────┐
      │               │           │             │  containerd  │ démon
      │               │           │             └──────┬───────┘
┌─────▼─────┐         ├───────────┤             ┌──────▼───────┐
│  shim     │         │  conmon   │             │   shim       │ un par conteneur
└─────┬─────┘         └─────┬─────┘             └──────┬───────┘
┌─────▼─────┐         ┌─────▼─────┐             ┌──────▼───────┐
│   runc    │         │   crun    │             │    runc      │ runtime OCI
└─────┬─────┘         └─────┬─────┘             └──────┬───────┘
      └─────────────────────┴───── noyau Linux ────────┘
```

> 📌 **À retenir** : les trois piles se terminent de la même façon, par un **runtime OCI** qui demande au **même noyau** de créer un processus isolé. Ce qui change, c'est tout ce qui se trouve **au-dessus** : démon ou non, root ou non, une machine ou un cluster.

### 1.3.2. Docker, Podman, containerd, CRI-O

| | **Docker** | **Podman** | **containerd** | **CRI-O** |
|---|---|---|---|---|
| Éditeur | Docker Inc. | Red Hat (communauté containers) | CNCF (issu de Docker) | CNCF (issu de Red Hat) |
| Public visé | Développeurs, serveurs | Développeurs, serveurs, postes | **Brique** pour d'autres outils | **Uniquement** Kubernetes |
| Démon | Oui (`dockerd` + `containerd`) | **Non** | Oui | Oui |
| Rootless | Possible (mode à installer) | **Par défaut** pour un utilisateur | Possible | Non |
| CLI | `docker` | `podman` (compatible `docker`) | `ctr` (débogage), `nerdctl` | `crictl` (débogage) |
| Pods | Non | **Oui** | Via Kubernetes | Via Kubernetes |
| Runtime OCI par défaut | `runc` | `crun` | `runc` | `crun` ou `runc` |
| Utilisé par Kubernetes | Non (depuis 1.24) | Non | **Oui** (k3s, EKS, GKE, AKS…) | **Oui** (OpenShift…) |

> 💡 **containerd est partout** : il est sous Docker, sous la plupart des distributions Kubernetes… et sous le cluster k3s du labo. Quand Kubernetes « lance un conteneur », c'est en réalité containerd qui le fait, puis `runc`.

### 1.3.3. La CRI : comment Kubernetes lance des conteneurs

Kubernetes ne lance **pas** lui-même de conteneurs. Sur chaque nœud, l'agent **kubelet** reçoit la liste des pods à exécuter, puis **délègue** à un moteur via une interface standard : la **CRI** (*Container Runtime Interface*), une API gRPC introduite en 2016 (Kubernetes 1.5).

```
  kubelet ──CRI (gRPC)──► containerd ou CRI-O ──► runc / crun ──► conteneurs
```

La CRI ne parle pas de « conteneurs » isolés, mais de **pods** : le kubelet demande d'abord un *sandbox* de pod (les namespaces partagés), puis y ajoute les conteneurs. C'est pourquoi on trouve, sur un nœud Kubernetes, un petit conteneur **`pause`** par pod : il ne fait rien, sinon **détenir** les namespaces du pod.

```bash
# Les namespaces réseau du nœud : un par pod, chacun tenu par un processus /pause
sudo lsns -t net -o NS,TYPE,NPROCS,PID,USER,COMMAND | head -5
```

```
        NS TYPE NPROCS   PID USER  COMMAND
4026531840 net     164     1 root  /sbin/init
4026532200 net       3 11928 65535 /pause
4026532279 net       1 12771 root  registry serve /etc/distribution/config.yml
4026532353 net       2 12015 65532 /pause
```

> 💡 Le conteneur `pause` de Kubernetes est l'équivalent exact du conteneur **infra** des pods Podman (chapitre 4).

**Ce qui a changé** : jusqu'à **Kubernetes 1.24** (2022), le kubelet pouvait piloter le **démon Docker** grâce à une couche d'adaptation, le *dockershim*. Elle a été **retirée** : Kubernetes parle désormais **directement** à containerd ou CRI-O.

> ⚠️ « Kubernetes n'utilise plus Docker » ne signifie **pas** que Kubernetes refuse les images Docker. Il n'utilise plus le **démon** Docker comme moteur. Les images, elles, sont au format **OCI** et tournent sans modification.

Sur un nœud, l'outil **`crictl`** parle CRI, comme le kubelet. C'est l'outil de débogage du nœud (chapitre 10) :

```bash
# Conteneurs et pods vus par containerd, sur cp1
sudo k3s crictl ps --name coredns
sudo k3s crictl pods --namespace kube-system | head -3
```

```
CONTAINER           IMAGE               CREATED             STATE               NAME                ATTEMPT
4e69f1c60fcac       881cbdacb8c16       12 minutes ago      Running             coredns             0
POD ID              CREATED             STATE               NAME                                      NAMESPACE
44208550c974b       12 minutes ago      Ready               traefik-587fc9b5d6-kdv24                  kube-system
85e5b9267cddb       12 minutes ago      Ready               svclb-traefik-e3144995-7zdbx              kube-system
```

> 💡 k3s embarque `kubectl`, `crictl` et `ctr` dans son unique binaire : `k3s crictl`, `k3s ctr`. Sur une autre distribution, `crictl` s'installe à part.

### 1.3.4. Une image, plusieurs moteurs

Démontrons l'interopérabilité de bout en bout : une image **construite avec Podman**, **poussée** dans le registre du labo, puis exécutée par **Podman**, par **containerd** et par **Kubernetes**.

```bash
cd ~/demos/01
cat Containerfile
```

```dockerfile
FROM docker.io/library/alpine:3.22
CMD ["sh", "-c", "echo Bonjour depuis $(hostname), noyau $(uname -r)"]
```

> 💡 **`Containerfile`** est le nom neutre d'un **Dockerfile** : même syntaxe, même contenu. Podman cherche `Containerfile` puis `Dockerfile` ; Docker, l'inverse (chapitre 3).

```bash
# 1. Construire et pousser avec Podman
podman build -t cp1:5000/bonjour:1.0 .
podman push cp1:5000/bonjour:1.0

# 2. Exécuter avec Podman
podman run --rm cp1:5000/bonjour:1.0
```

```
Bonjour depuis e93de6570f10, noyau 6.12.48+deb13-amd64
```

```bash
# 3. Tirer et exécuter avec containerd, le moteur de k3s (outils de bas niveau)
sudo k3s crictl pull cp1:5000/bonjour:1.0
sudo k3s ctr -n k8s.io run --rm cp1:5000/bonjour:1.0 bonjour
```

```
Image is up to date for sha256:e15a60939fd77cd7a3d96e2891865f8926829e3fa19294bdeecdd0f67a0f11f1
Bonjour depuis cp1, noyau 6.12.48+deb13-amd64
```

```bash
# 4. Exécuter avec Kubernetes : le scheduler choisit un nœud du cluster
kubectl run bonjour --image=cp1:5000/bonjour:1.0 --restart=Never
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/bonjour
kubectl logs bonjour
kubectl get pod bonjour -o wide
```

```
Bonjour depuis bonjour, noyau 6.12.48+deb13-amd64
NAME      READY   STATUS      RESTARTS   AGE   IP          NODE    NOMINATED NODE   READINESS GATES
bonjour   0/1     Completed   0          2s    10.42.2.6   node2   <none>           <none>
```

| Moteur | Nom d'hôte affiché | Pourquoi |
|---|---|---|
| Podman | `e93de6570f10` | Podman donne au conteneur l'identifiant court du conteneur comme nom d'hôte (comme Docker). |
| `ctr` (containerd) | `cp1` | `ctr` est un outil de **bas niveau** : il ne configure ni réseau ni nom d'hôte propre. |
| Kubernetes | `bonjour` | Le nom d'hôte d'un conteneur est le **nom du pod**. |

Le **noyau** est le même partout (`6.12.48`) : le conteneur partage toujours celui du nœud qui l'exécute. Et l'**identifiant de l'image** (`e15a6093…`, le digest de sa configuration) est **identique** pour Podman et containerd : c'est bien la même image.

> 💡 Le **digest du manifeste** affiché par `podman image inspect` peut différer de celui du registre (`skopeo inspect`) : à l'envoi, Podman **recompresse** les couches, ce qui produit un nouveau manifeste. L'**identifiant de l'image** (digest de la configuration) et les **diff_ids** (digests des couches décompressées) ne changent pas : le contenu est le même.

```bash
# Nettoyage
kubectl delete pod bonjour
podman rmi cp1:5000/bonjour:1.0
```

> 📌 **À retenir** : la chaîne **build → registre → run** est la même quel que soit l'outil. Le reste de la formation s'appuie dessus : on construit avec **Podman** (chapitres 2 à 4), on pousse dans **`cp1:5000`**, et **Kubernetes** exécute (chapitres 5 à 11).

---

## Résumé

- Un **conteneur** est un **processus** de l'hôte, isolé par les **namespaces** (ce qu'il voit) et limité par les **cgroups v2** (ce qu'il consomme). Il **partage le noyau** de l'hôte.
- Avec **Podman rootless**, le conteneur appartient à l'**utilisateur** qui l'a lancé : le namespace **user** fait de root dans le conteneur un utilisateur ordinaire sur l'hôte.
- L'**OCI** standardise trois choses : le format des **images** (*image-spec*), leur **exécution** (*runtime-spec*) et les **registres** (*distribution-spec*). C'est ce qui rend Docker, Podman et Kubernetes interchangeables.
- Une image OCI est un **index** (multi-plateforme), des **manifestes**, une **configuration** et des **couches**, tous adressés par **digest** SHA-256. Un tag est mobile, un digest est immuable.
- Un **runtime bas niveau** (`runc`, `crun`) exécute un **bundle** (`config.json` + `rootfs`) ; un **moteur** (Podman, containerd, CRI-O) gère tout le reste : images, réseau, stockage, cycle de vie.
- **Kubernetes** délègue l'exécution à un moteur compatible **CRI** (containerd, CRI-O). Le *dockershim* a disparu en 1.24, mais les images construites avec Docker ou Podman tournent sans modification.

---

## Glossaire

| Terme | Définition |
|---|---|
| **Blob** | Fichier d'une image (manifeste, configuration ou couche), stocké et désigné par son digest. |
| **Bundle OCI** | Dossier contenant un `rootfs/` et un `config.json`, prêt à être exécuté par un runtime OCI. |
| **cgroups v2** | Hiérarchie unifiée des *control groups* du noyau Linux, qui limitent et mesurent les ressources d'un groupe de processus. |
| **`conmon`** | Petit processus de surveillance lancé par Podman (et CRI-O) pour chaque conteneur. |
| **containerd** | Moteur de conteneurs (démon) de la CNCF, utilisé par Docker et par la plupart des distributions Kubernetes. |
| **Configuration d'image** (*image config*) | Blob JSON décrivant l'exécution par défaut d'une image (commande, environnement, utilisateur…) ; son digest est l'identifiant de l'image. |
| **CRI** | *Container Runtime Interface* : API gRPC par laquelle le kubelet pilote un moteur de conteneurs. |
| **CRI-O** | Moteur de conteneurs conçu uniquement pour Kubernetes (OpenShift). |
| **`crictl`** | Client en ligne de commande de la CRI, pour déboguer un nœud Kubernetes. |
| **`crun`** | Runtime OCI écrit en C, utilisé par défaut par Podman. |
| **Digest** | Empreinte (SHA-256) du contenu d'un blob ; désigne ce contenu de façon unique et immuable. |
| **Dockershim** | Couche d'adaptation qui permettait au kubelet de piloter le démon Docker ; retirée en Kubernetes 1.24. |
| **Index d'image** (*image index*) | Liste de manifestes, un par plateforme ; appelé *manifest list* dans le format Docker. |
| **Manifeste** (*manifest*) | Document JSON qui désigne la configuration et les couches d'une image pour une plateforme. |
| **Moteur** (runtime de haut niveau) | Logiciel qui gère les images, le stockage, le réseau et le cycle de vie des conteneurs, et délègue l'exécution à un runtime OCI. |
| **Namespace** | Mécanisme du noyau qui donne à un groupe de processus sa propre vue d'une ressource (processus, réseau, montages, UID…). |
| **OCI** | *Open Container Initiative* : organisation qui publie les standards des images, des runtimes et des registres de conteneurs. |
| **Pause** (conteneur) | Conteneur minimal qui détient les namespaces partagés d'un pod Kubernetes. |
| **Rootless** | Exécution de conteneurs par un utilisateur non privilégié, grâce au namespace user. |
| **`runc`** | Runtime OCI de référence, écrit en Go, issu de Docker. |
| **Tag** | Nom lisible et mobile d'une image (`alpine:3.22`), qui pointe vers un digest. |

---

## Travaux pratiques

> Prérequis : le laboratoire démarré (`vagrant up` dans `lab/`), connexion sur **`cp1`** (`vagrant ssh cp1`), en tant que `vagrant`. Fichiers dans `~/demos/01/`. Les images `alpine:3.22` et `busybox:1.37` sont pré-téléchargées.
>
> Solutions : [Exercices/01_RappelsConteneursOCI.md](Exercices/01_RappelsConteneursOCI.md)

### TP 1 — Un conteneur vu de l'hôte

1. Lancez un conteneur Podman `tp1` (`alpine:3.22`, `sleep 1000`) en arrière-plan. Retrouvez son PID sur l'hôte. Qui en est le propriétaire ? Quel est son processus parent ?
2. Comparez les namespaces du conteneur et ceux de votre shell. Lesquels sont isolés ? Lequel ne l'est pas ?
3. Affichez le `uid_map` du conteneur, puis `id` **dans** le conteneur. Expliquez pourquoi le conteneur se croit root.
4. Créez un fichier dans le conteneur (`podman exec tp1 touch /tmp/fichier`). Retrouvez-le **depuis l'hôte** (indice : `podman mount` n'est pas disponible directement en rootless, utilisez `/proc/<PID>/root`). Quel est son propriétaire vu de l'hôte ?

### TP 2 — Limites de ressources

1. Lancez un conteneur `tp2` limité à **100 Mo** de mémoire, **0,25 CPU** et **20 processus**.
2. Retrouvez ces trois limites dans les fichiers du cgroup du conteneur, **depuis l'hôte** puis **depuis le conteneur**.
3. Dans le conteneur, essayez de lancer 30 processus `sleep` en arrière-plan. Que se passe-t-il ?
4. Provoquez un dépassement de mémoire. Relevez le code de sortie et la valeur de `OOMKilled`.

### TP 3 — Disséquer une image OCI

1. Avec `skopeo inspect --raw`, affichez l'index de `docker.io/library/nginx:1.28-alpine`. Combien de plateformes propose-t-il ? Que sont les entrées `unknown/unknown` ?
2. Copiez l'image dans un dossier au format OCI (`oci:tp3-nginx:1.28`). Combien de couches compte-t-elle ?
3. Dans la configuration, retrouvez la commande de démarrage (`Entrypoint`, `Cmd`), le signal d'arrêt et les ports exposés.
4. Vérifiez avec `sha256sum` que le nom d'un blob est bien l'empreinte de son contenu. Que se passerait-il si un octet de la couche était modifié ?

### TP 4 — Un conteneur sans moteur

1. À partir de la couche de l'image `busybox:1.37` (copiée au format OCI avec Skopeo), créez un bundle `tp4/` avec `crun spec --rootless`.
2. Modifiez `config.json` pour que le conteneur affiche son PID, son nom d'hôte et la liste de ses interfaces réseau (`ip addr`), puis lancez-le avec `crun run`.
3. Changez le nom d'hôte dans `config.json` et relancez. Quelle interface réseau voyez-vous ? Pourquoi n'y a-t-il pas d'`eth0` ?
4. Citez trois choses qu'un `podman run` fait et que `crun run` n'a pas faites.

### TP 5 — Une image, trois moteurs

1. Écrivez un `Containerfile` dans `~/demos/01/tp5/` qui affiche `TP5 sur <nom d'hôte>`. Construisez l'image `cp1:5000/tp5:1.0` et poussez-la.
2. Vérifiez qu'elle est dans le registre (`curl http://cp1:5000/v2/_catalog`).
3. Exécutez-la avec Podman, avec `k3s ctr`, puis dans un pod Kubernetes. Comparez les noms d'hôte affichés et expliquez.
4. Comparez l'identifiant de l'image vu par Podman (`podman image inspect`) et par containerd (`crictl images --digests`). Qu'en déduisez-vous ?

---

➡️ **Chapitre suivant** : [2. Podman : architecture et rootless](02_PodmanArchitectureRootless.md)
