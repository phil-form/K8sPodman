# Chapitre 3 — Podman au quotidien

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - utiliser Podman **à la place de Docker** : correspondance des commandes, paquet `podman-docker`, différences à connaître ;
> - maîtriser la résolution des **noms courts** d'images et la configuration des **registres** (`registries.conf`) ;
> - **construire** une image avec `podman build`, en choisissant le **format** (OCI ou Docker), et la publier dans un registre ;
> - construire une image **sans Containerfile** avec **Buildah**, et inspecter ou copier des images **sans les télécharger** avec **Skopeo** ;
> - gérer **volumes**, **réseaux** (DNS entre conteneurs) et **secrets** ;
> - faire tourner une application **multi-conteneurs** : contrôles de santé, redémarrage, `podman compose` ;
> - situer **Podman Desktop** et `podman machine` pour les postes Windows et macOS.

> 💡 Prérequis : [chapitre 2](02_PodmanArchitectureRootless.md) (rootless, `pasta`, magasins). Ce chapitre reprend les sections 14.1.3, 14.2.1 et 14.2.3 de la formation Docker avancée. Les notions Docker (Dockerfile, volumes, réseaux, Compose) sont supposées connues : on se concentre sur **ce qui change** avec Podman. Les commandes se lancent sur **`cp1`** en tant que `vagrant`.

---

## Sommaire

- [Passer de Docker à Podman](#passer-de-docker-à-podman)
- [3.1. Une CLI compatible Docker](#31-une-cli-compatible-docker)
  - [3.1.1. Correspondance des commandes et `podman-docker`](#311-correspondance-des-commandes-et-podman-docker)
  - [3.1.2. Registres, noms courts et `registries.conf`](#312-registres-noms-courts-et-registriesconf)
- [3.2. Images](#32-images)
  - [3.2.1. Construire avec `podman build`](#321-construire-avec-podman-build)
  - [3.2.2. Buildah : construire sans Containerfile](#322-buildah--construire-sans-containerfile)
  - [3.2.3. Skopeo : inspecter, copier, synchroniser](#323-skopeo--inspecter-copier-synchroniser)
- [3.3. Volumes, réseaux et secrets](#33-volumes-réseaux-et-secrets)
  - [3.3.1. Volumes et *bind mounts*](#331-volumes-et-bind-mounts)
  - [3.3.2. Réseaux Podman (netavark, DNS)](#332-réseaux-podman-netavark-dns)
  - [3.3.3. Secrets](#333-secrets)
- [3.4. Applications multi-conteneurs](#34-applications-multi-conteneurs)
  - [3.4.1. Santé, redémarrage et dépendances](#341-santé-redémarrage-et-dépendances)
  - [3.4.2. `podman compose`](#342-podman-compose)
  - [3.4.3. Podman Desktop et `podman machine`](#343-podman-desktop-et-podman-machine-windows-macos)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Passer de Docker à Podman

Au quotidien, Podman se manipule **comme Docker** : mêmes commandes, mêmes images, même Containerfile (alias Dockerfile). La migration d'une équipe tient souvent en une ligne (`alias docker=podman`). Les surprises viennent de quelques différences de **conception**, que ce chapitre passe en revue une par une :

| Sujet | Docker | Podman | Section |
|---|---|---|---|
| Nom d'image court (`nginx`) | Toujours `docker.io/library/` | Selon `registries.conf` (alias, liste de recherche, question) | 3.1.2 |
| `HEALTHCHECK` dans le Dockerfile | Toujours pris en compte | Ignoré au format **OCI** (défaut) : construire au format **docker** | 3.2.1 |
| Outils autour des images | Tout dans `docker` | `podman` + **Buildah** (construire) + **Skopeo** (registres) | 3.2 |
| Réseau par défaut | `bridge`, sans DNS | `podman`, **sans DNS** non plus | 3.3.2 |
| Secrets | Pas de commande pour un conteneur seul (Compose seulement) | **`podman secret`**, en fichier ou en variable | 3.3.3 |
| Redémarrage | Le démon relance les conteneurs | `conmon` les relance ; au boot, il faut **systemd** | 3.4.1 |
| Compose | `docker compose` intégré | `podman compose` délègue à un **fournisseur** | 3.4.2 |
| Windows / macOS | Docker Desktop | **Podman Desktop**, `podman machine` | 3.4.3 |

---

## 3.1. Une CLI compatible Docker

### 3.1.1. Correspondance des commandes et `podman-docker`

Les commandes et la plupart des options sont **identiques** :

| Tâche | Docker | Podman |
|---|---|---|
| Lancer, lister, arrêter | `docker run / ps / stop / rm` | `podman run / ps / stop / rm` |
| Journaux, exécution, inspection | `docker logs / exec / inspect` | `podman logs / exec / inspect` |
| Images | `docker build / pull / push / images / rmi` | `podman build / pull / push / images / rmi` |
| Volumes, réseaux | `docker volume / network …` | `podman volume / network …` |
| Nettoyage | `docker system prune / df` | `podman system prune / df` |
| Compose | `docker compose up` | `podman compose up` |
| **Propre à Podman** | — | `podman pod …`, `podman kube …`, `podman unshare`, `podman secret`, `podman auto-update`, `podman healthcheck run` |

Le paquet **`podman-docker`** (installé dans le labo) fournit une commande `docker` qui n'est qu'un **script** :

```bash
cat /usr/bin/docker
```

```sh
#!/bin/sh
[ -e /etc/containers/nodocker ] || [ -e "${XDG_CONFIG_HOME-$HOME/.config}/containers/nodocker" ] || \
echo "Emulate Docker CLI using podman. Create /etc/containers/nodocker to quiet msg." >&2
exec /usr/bin/podman "$@"
```

```bash
docker --version
docker run --rm alpine:3.22 id -u
```

```
podman version 5.4.2
0
```

> 💡 Le fichier `/etc/containers/nodocker` (créé dans le labo) supprime l'avertissement « *Emulate Docker CLI using podman* ». Le paquet fournit aussi `/var/run/docker.sock` comme lien vers le socket **rootful** de Podman, pour les outils qui le cherchent à cet endroit.

Quelques options courantes chez Podman n'existent pas chez Docker :

| Option | Effet |
|---|---|
| `--replace` | Remplace un conteneur existant du même nom (au lieu de l'erreur *name already in use*) |
| `--requires <conteneur>` | Démarre d'abord le conteneur indiqué (dépendance) |
| `--health-on-failure restart` | Action quand le contrôle de santé échoue (section 3.4.1) |
| `--userns`, `:U` | Gestion des UID en rootless (chapitre 2) |
| `--pod <pod>` | Place le conteneur dans un pod (chapitre 4) |

### 3.1.2. Registres, noms courts et `registries.conf`

Avec Docker, `nginx` signifie **toujours** `docker.io/library/nginx`. Podman ne fait pas cette hypothèse : un nom **court** (*short name*), sans registre, est résolu selon la configuration de `/etc/containers/registries.conf` (et `registries.conf.d/`, puis `~/.config/containers/registries.conf`).

**L'ordre de résolution d'un nom court** :

```
podman pull alpine:3.22
        │
        ▼
1. Alias connu ? ──── oui ──▶ shortnames.conf : "alpine" = "docker.io/library/alpine"
        │ non
        ▼
2. unqualified-search-registries
        ├── un seul registre ───────▶ utilisé directement
        └── plusieurs registres
               ├── terminal interactif ──▶ question : « Please select an image »
               └── pas de terminal ──────▶ essai dans l'ordre de la liste
```

Les **alias** évitent toute ambiguïté pour les images connues : le paquet en fournit environ 130 (`/etc/containers/registries.conf.d/shortnames.conf`), et Podman mémorise vos choix dans `~/.cache/containers/short-name-aliases.conf`.

```bash
grep -E '"(alpine|python)"' /etc/containers/registries.conf.d/shortnames.conf
```

```
  "alpine" = "docker.io/library/alpine"
  "python" = "docker.io/library/python"
```

`nginx`, lui, n'a **pas** d'alias : il est résolu par la liste de recherche, ce que Podman annonce.

```bash
podman pull nginx:1.28-alpine
```

```
Resolving "nginx" using unqualified-search registries (/etc/containers/registries.conf.d/50-formation.conf)
Trying to pull docker.io/library/nginx:1.28-alpine...
```

Avec plusieurs registres de recherche et un terminal, Podman **pose la question** :

```
? Please select an image:
  ▸ quay.io/redis:8-alpine
    docker.io/library/redis:8-alpine
```

> ⚠️ **Le risque des noms courts** : si la liste contient plusieurs registres, quelqu'un peut publier une image `redis` sur le **premier** registre essayé, et un script sans terminal la tirera à la place de l'officielle (*typosquatting*, confusion de dépôt). En production, écrivez **toujours** le nom complet : `docker.io/library/redis:8-alpine`.

Le laboratoire ajoute sa configuration dans un fichier séparé, plutôt que de modifier celui du paquet :

```bash
cat /etc/containers/registries.conf.d/50-formation.conf
```

```toml
# Noms courts (« nginx », « node:22 ») résolus sur Docker Hub, comme avec Docker (chapitre 3)
unqualified-search-registries = ["docker.io"]

[[registry]]
prefix   = "docker.io"
location = "docker.io"
[[registry.mirror]]
location = "mirror.gcr.io"     # miroir : évite les limites de téléchargement de Docker Hub

[[registry]]
location = "cp1:5000"
insecure = true                # registre du labo, en HTTP
```

| Réglage | Rôle |
|---|---|
| `unqualified-search-registries` | Registres essayés pour un nom court |
| `[[registry]]` `prefix` / `location` | Réécrire un préfixe vers un autre emplacement |
| `[[registry.mirror]]` | Miroirs essayés **avant** le registre (cache, réseau fermé) |
| `insecure = true` | Autoriser HTTP ou un certificat non vérifié |
| `blocked = true` | Interdire un registre |
| `short-name-mode` | `enforcing` (défaut : question ou erreur), `permissive`, `disabled` |

> 💡 **Authentification** : `podman login registre` enregistre les identifiants dans `${XDG_RUNTIME_DIR}/containers/auth.json` (effacé à la déconnexion), et non dans `~/.docker/config.json`. Podman lit aussi ce dernier s'il existe. Les mêmes fichiers servent à Buildah, Skopeo, et à CRI-O côté Kubernetes : c'est la bibliothèque commune `containers/image`.

---

## 3.2. Images

### 3.2.1. Construire avec `podman build`

`podman build` lit un **Containerfile** (ou, à défaut, un Dockerfile) et s'utilise comme `docker build`. En coulisse, c'est **Buildah** (section 3.2.2), intégré à Podman sous forme de bibliothèque.

**Le piège du format.** Podman produit par défaut des images au format **OCI**, alors que Docker produit le format **Docker v2**. Ils sont presque identiques… sauf que la spécification OCI ne connaît pas certaines instructions de Docker, dont **`HEALTHCHECK`** :

```bash
cd ~/demos/03/site
cat Containerfile
```

```dockerfile
FROM docker.io/library/nginx:1.28-alpine
COPY index.html /usr/share/nginx/html/
HEALTHCHECK --interval=10s --timeout=3s CMD wget -qO /dev/null http://127.0.0.1/ || exit 1
```

```bash
podman build -t site:oci .
podman build --format docker -t site:docker .
podman inspect site:oci --format '{{.HealthCheck}}'
podman inspect site:docker --format '{{.HealthCheck}}'
```

```
level=warning msg="HEALTHCHECK is not supported for OCI image format and will be ignored. Must use `docker` format"
<nil>
{[CMD-SHELL wget -qO /dev/null http://127.0.0.1/ || exit 1] 0s 0s 10s 3s 0}
```

> ⚠️ L'avertissement passe facilement inaperçu dans une longue sortie de build. Pour toutes les images qui comptent sur leur `HEALTHCHECK`, construisez avec **`--format docker`** (ou exportez `BUILDAH_FORMAT=docker`). Sans `HEALTHCHECK`, le format OCI convient parfaitement. Kubernetes, lui, **ignore** `HEALTHCHECK` de toute façon : il utilise ses propres sondes (chapitre 8).

**Publier dans un registre** : comme avec Docker, on étiquette l'image avec le nom du registre, puis on la pousse.

```bash
podman tag site:docker cp1:5000/site:1.0
podman push cp1:5000/site:1.0
```

Les options de `podman build` utiles au quotidien :

| Option | Rôle |
|---|---|
| `-t nom:tag` | Nom de l'image (plusieurs `-t` possibles) |
| `-f fichier` | Containerfile à utiliser (`Containerfile`, puis `Dockerfile` par défaut) |
| `--format docker` | Format Docker v2 (nécessaire pour `HEALTHCHECK`, `SHELL`, `ONBUILD`) |
| `--build-arg NOM=val` | Valeur d'un `ARG` |
| `--target étape` | S'arrêter à une étape d'un build multi-étapes |
| `--no-cache`, `--pull` | Ignorer le cache, retélécharger l'image de base |
| `--secret id=…,src=…` | Fournir un secret au build sans l'inscrire dans l'image |
| `--platform linux/arm64` | Construire pour une autre architecture (nécessite `qemu-user-static`) |
| `--manifest nom` | Ajouter le résultat à une liste multi-architectures |

> 💡 `podman image tree image` affiche les **couches** d'une image et les images qui les partagent ; `podman history` montre l'instruction qui a produit chaque couche.

### 3.2.2. Buildah : construire sans Containerfile

**Buildah** est l'outil de construction d'images de l'écosystème Podman. `podman build` l'utilise en interne, mais Buildah s'emploie aussi **seul**, avec une approche différente : au lieu d'un fichier déclaratif, on construit l'image **pas à pas**, par des commandes shell.

| Commande Buildah | Équivalent Containerfile |
|---|---|
| `buildah from image` | `FROM image` (crée un conteneur de travail) |
| `buildah run $c -- cmd` | `RUN cmd` |
| `buildah copy $c src dst` | `COPY src dst` |
| `buildah config --cmd / --env / --port / --user / --label $c` | `CMD`, `ENV`, `EXPOSE`, `USER`, `LABEL` |
| `buildah commit $c image` | (fin du build) écrit l'image |
| `buildah mount $c` | — : monte le système de fichiers du conteneur sur l'hôte |

```bash
cat ~/demos/03/construire.sh
```

```sh
#!/bin/sh
# Construire une image avec Buildah, sans Containerfile
set -e
c=$(buildah from docker.io/library/alpine:3.22)          # conteneur de travail
buildah run "$c" -- apk add --no-cache curl               # comme RUN
buildah config --cmd '["curl", "--version"]' \
               --label auteur=formation "$c"              # comme CMD et LABEL
buildah commit "$c" localhost/outil-curl:1.0              # écrit l'image
buildah rm "$c"                                           # supprime le conteneur de travail
```

```bash
~/demos/03/construire.sh > /dev/null
podman run --rm outil-curl:1.0 2>&1 | head -1
```

```
curl 8.14.1 (x86_64-alpine-linux-musl) libcurl/8.14.1 OpenSSL/3.5.9 zlib/1.3.2 brotli/1.1.1 zstd/1.6.0 …
```

**Pourquoi s'en servir ?**

- **Toute la puissance du shell** : boucles, conditions, variables, sans les contorsions d'un Containerfile.
- **Images minimales** : `buildah from scratch` puis `buildah mount` permet de copier des fichiers dans une image **vide** avec les outils de l'**hôte** (le gestionnaire de paquets de l'hôte peut installer dans l'image avec `--installroot`), sans shell ni outil dans l'image finale.
- **Sans démon ni privilège** : idéal dans une chaîne CI, y compris dans un conteneur.

```bash
c=$(buildah from scratch)
buildah unshare sh -c "m=\$(buildah mount $c); echo \$m; cp /etc/os-release \$m/; ls \$m"
buildah rm $c
```

```
/home/vagrant/.local/share/containers/storage/overlay/b55b8223…/merged
os-release
```

> ⚠️ En rootless, `buildah mount` doit être lancé **dans** le namespace user (`buildah unshare`) : c'est là que le montage existe, comme `podman unshare` au chapitre 2.

> 💡 `buildah` et `podman` partagent le **même magasin** : une image construite avec l'un est immédiatement visible par l'autre. En revanche, les conteneurs de travail de Buildah n'apparaissent que dans `buildah containers` (ou `podman ps -a --external`).

### 3.2.3. Skopeo : inspecter, copier, synchroniser

**Skopeo** travaille directement **sur les registres**, sans télécharger les images dans le magasin local et sans les exécuter.

| Commande | Rôle |
|---|---|
| `skopeo inspect docker://image` | Métadonnées (couches, configuration, architecture) **sans tirer** l'image |
| `skopeo inspect --raw` / `--config` | Manifeste brut, configuration complète |
| `skopeo list-tags docker://dépôt` | Étiquettes disponibles dans un dépôt |
| `skopeo copy source destination` | Copier d'un registre à un autre, ou vers un format local |
| `skopeo sync` | Copier en masse (un dépôt entier, une liste) : miroir d'un réseau isolé |
| `skopeo delete docker://image` | Supprimer une image d'un registre (si celui-ci l'autorise) |

Les images sont désignées par un **transport** suivi d'un nom :

| Transport | Désigne |
|---|---|
| `docker://registre/dépôt:tag` | Un registre (API *Distribution*) |
| `containers-storage:image` | Le magasin local de Podman/Buildah |
| `oci:dossier:tag` | Un dossier au format OCI (*image layout*, chapitre 1) |
| `docker-archive:fichier.tar` | Une archive `docker save` |
| `dir:dossier` | Un dossier de fichiers bruts |

```bash
# Que contient l'image postgres ? Sans la télécharger
skopeo inspect --config docker://docker.io/library/postgres:17-alpine \
  | jq '.config | {User, ExposedPorts, Volumes, Entrypoint, StopSignal}'
```

```json
{
  "User": null,
  "ExposedPorts": { "5432/tcp": {} },
  "Volumes": { "/var/lib/postgresql/data": {} },
  "Entrypoint": [ "docker-entrypoint.sh" ],
  "StopSignal": "SIGINT"
}
```

```bash
# Copier une image du magasin local vers le registre du labo, puis lister les tags
skopeo copy containers-storage:localhost/site:oci docker://cp1:5000/site:oci
skopeo list-tags docker://cp1:5000/site
skopeo inspect --raw docker://cp1:5000/site:oci | jq -r .mediaType
skopeo inspect --raw docker://cp1:5000/site:1.0 | jq -r .mediaType
```

```
{
    "Repository": "cp1:5000/site",
    "Tags": [ "1.0", "oci" ]
}
application/vnd.oci.image.manifest.v1+json
application/vnd.docker.distribution.manifest.v2+json
```

> 💡 Usages typiques de Skopeo : vérifier qu'une étiquette existe avant un déploiement, comparer le **digest** d'une image en production avec celui du registre, alimenter le registre d'un réseau **isolé** (`skopeo sync` vers un dossier, transfert, puis `skopeo sync` vers le registre interne), promouvoir une image d'un registre de test vers celui de production **sans** la retélécharger ni la reconstruire.

---

## 3.3. Volumes, réseaux et secrets

### 3.3.1. Volumes et *bind mounts*

Les volumes s'utilisent comme avec Docker. Les différences tiennent au rootless (chapitre 2) :

| Type | Syntaxe | Stockage | Propriété des fichiers (rootless) |
|---|---|---|---|
| Volume nommé | `-v donnees:/data` | `~/.local/share/containers/storage/volumes/` | Gérée par Podman (adaptée à l'image) |
| *Bind mount* | `-v ./dossier:/data` | Le dossier de l'hôte | **À gérer** : `:U`, `podman unshare chown`, `keep-id` |
| tmpfs | `--tmpfs /tmp` ou `--mount type=tmpfs,dst=/t,tmpfs-size=10m` | Mémoire | — |
| Volume d'image | `--mount type=image,src=image,dst=/x` | Une image, montée en lecture | — |

Podman ajoute quelques commandes pratiques :

```bash
podman volume create donnees
podman run --rm -v donnees:/d alpine:3.22 sh -c 'echo bonjour > /d/f'
podman volume export donnees -o donnees.tar        # sauvegarde en archive tar
podman volume create copie
podman volume import copie donnees.tar             # restauration dans un autre volume
podman run --rm -v copie:/d alpine:3.22 cat /d/f
```

```
bonjour
```

| Option de montage | Effet |
|---|---|
| `ro` | Lecture seule |
| `U` | `chown` du contenu vers l'utilisateur du conteneur (chapitre 2) |
| `z` / `Z` | Étiquette SELinux partagée / privée (chapitre 2) |
| `noexec`, `nosuid`, `nodev` | Options de montage classiques |
| `idmap` | Montage **avec correspondance d'UID** : sans `chown`, les fichiers apparaissent avec les bons UID (noyau récent) |

**Un partage réseau : NFS**

Un volume peut aussi être un **partage NFS** : les fichiers vivent sur un serveur, et plusieurs machines y accèdent en même temps. Dans le labo, `cp1` exporte `/srv/nfs` au réseau `192.168.56.0/24` ; les trois VM ont le client NFS (paquet `nfs-common`, qui fournit `mount.nfs`).

```
   node1                                   cp1 (serveur NFS)
  ┌──────────────────────────┐            ┌──────────────────────────┐
  │ conteneur   /data ───────┼── NFS ────►│ /srv/nfs/podman          │
  │ (montage par Podman,     │  TCP 2049  │ /etc/exports.d/…         │
  │  ou par l'administrateur)│            │ root_squash : root → nobody
  └──────────────────────────┘            └──────────────────────────┘
```

Avec Podman **rootful**, le volume se déclare comme avec Docker ; Podman monte le partage au démarrage du conteneur et le démonte à son arrêt :

```bash
sudo podman volume create --opt type=nfs --opt device=cp1:/srv/nfs/podman partage
sudo podman run --rm -v partage:/data alpine:3.22 sh -c 'id -u; echo "écrit par root" > /data/root.txt; ls -ln /data'
```

```
0
total 4
-rw-r--r--    1 65534    65534           16 Dec 15 10:25 root.txt
```

Le conteneur tourne en root (`0`), mais le fichier appartient à **65534** (`nobody`) : c'est le **`root_squash`** du serveur NFS (actif par défaut). Le root d'une machine cliente n'est pas root sur le serveur ; un client compromis ne peut pas s'approprier les fichiers des autres. On ne le désactive pas (`no_root_squash`) pour arranger une application : on donne plutôt les bons droits au dossier exporté.

> ⚠️ La syntaxe Docker `--opt o=addr=192.168.56.121,rw --opt device=:/srv/nfs/podman` **échoue** avec Podman : `mount.nfs: Failed to resolve server : Name or service not known`. Docker fait l'appel système `mount` lui-même ; Podman appelle la commande `mount.nfs`, qui lit le serveur dans `device`. Écrivez `device=serveur:/chemin`.

En **rootless**, la même commande échoue au démarrage du conteneur :

```bash
podman volume create --opt type=nfs --opt device=cp1:/srv/nfs/podman partage
podman run --rm -v partage:/data alpine:3.22 ls /data
```

```
Error: mounting volume partage for container 43690e35868e…: /usr/sbin/start-statd: 10: cannot create /run/rpc.statd.lock: Permission denied
mount.nfs: rpc.statd is not running but is required for remote locking.
mount.nfs: Either use '-o nolock' to keep locks local, or start statd.
mount.nfs: Operation not permitted for cp1:/srv/nfs/podman on /home/vagrant/.local/share/containers/storage/volumes/partage/_data
```

Monter un système de fichiers réseau est réservé à **root** : le noyau ne l'autorise pas dans un *user namespace* (chapitre 2). La solution habituelle sépare les rôles : l'**administrateur** monte le partage sur l'hôte (`/etc/fstab`), l'**utilisateur** le monte dans son conteneur comme un simple dossier (*bind mount*).

```bash
# Administrateur
sudo mkdir -p /mnt/partage
echo 'cp1:/srv/nfs/podman  /mnt/partage  nfs  defaults,_netdev  0 0' | sudo tee -a /etc/fstab
sudo systemctl daemon-reload && sudo mount /mnt/partage
# Utilisateur (rootless)
podman run --rm -v /mnt/partage:/data alpine:3.22 sh -c 'echo "écrit en rootless" > /data/rootless.txt'
ls -ln /mnt/partage
```

```
total 8
-rw-r--r-- 1  1000  1000 19 Dec 15 10:26 rootless.txt
-rw-r--r-- 1 65534 65534 16 Dec 15 10:25 root.txt
```

Le root du conteneur rootless est `vagrant` (UID 1000) sur l'hôte : c'est sous cet UID que le serveur enregistre le fichier. Deux conséquences :

- un utilisateur **non root** du conteneur (`--user 1000`) écrit sous un **sous-UID** (100999 sur le serveur) : utilisez `--userns=keep-id` (chapitre 2) pour écrire sous votre propre UID ;
- `:U` est **refusé** (`lchown /mnt/partage: operation not permitted`) : sur NFS, seul root peut changer le propriétaire d'un fichier, et root est écrasé.

> 💡 `_netdev` indique à systemd que le montage attend le réseau. Avec Quadlet (chapitre 4), un fichier `.volume` accepte aussi `Type=nfs` et `Device=cp1:/srv/nfs/podman`, en rootful.

### 3.3.2. Réseaux Podman (netavark, DNS)

Podman 5 gère ses réseaux avec **netavark** (création des ponts et des règles) et **aardvark-dns** (résolution des noms de conteneurs). Comme chez Docker, le réseau **par défaut** (`podman`) **n'a pas de DNS** :

```bash
podman network inspect podman | jq '.[0] | {driver, dns_enabled, subnets}'
podman run -d --name a1 nginx:1.28-alpine
podman run --rm alpine:3.22 wget -qO- -T2 http://a1
```

```json
{ "driver": "bridge", "dns_enabled": false, "subnets": [ { "subnet": "10.88.0.0/16", "gateway": "10.88.0.1" } ] }
```

```
wget: bad address 'a1'
```

Sur un réseau **créé** par l'utilisateur, le DNS est actif : chaque conteneur est joignable par son **nom** et ses **alias** :

```bash
podman network create appnet
podman run -d --name a2 --network appnet --network-alias web nginx:1.28-alpine
podman run --rm --network appnet alpine:3.22 sh -c 'wget -qO- -T2 http://web | grep -o "<title>.*</title>"; grep nameserver /etc/resolv.conf'
```

```
<title>Welcome to nginx!</title>
nameserver 10.89.0.1
```

En rootless, ces réseaux vivent dans un **namespace réseau dédié** (le *rootless netns*), créé par `pasta` et partagé par tous les conteneurs de l'utilisateur : le pont `podman1` et le serveur `aardvark-dns` y tournent, sous l'identité de `vagrant`.

```bash
podman unshare --rootless-netns ip -4 -o addr | awk '{print $2, $4}'
ps -o user,args -C aardvark-dns
```

```
lo 127.0.0.1/8
eth0 10.0.2.15/24
podman1 10.89.0.1/24
USER     COMMAND
vagrant  /usr/lib/podman/aardvark-dns --config /run/user/1000/containers/networks/aardvark-dns -p 53 run
```

```
            Hôte (cp1)                       rootless netns (pasta)
  ┌───────────────────────────┐      ┌────────────────────────────────────┐
  │ client ──▶ :8080          │      │  podman1 10.89.0.1 (+ aardvark-dns) │
  │            rootlessport ──┼─────▶│     ├── web  10.89.0.4              │
  │                           │      │     ├── api  10.89.0.3              │
  └───────────────────────────┘      │     └── db   10.89.0.2              │
                                      └────────────────────────────────────┘
```

| Sujet | Réseau par défaut (rootless) | Réseau créé (`--network appnet`) |
|---|---|---|
| Mode | `pasta` (chaque conteneur a sa propre copie de l'interface de l'hôte) | Pont `podman1` dans le *rootless netns* |
| DNS entre conteneurs | Non | **Oui** (nom, `--network-alias`) |
| Communication entre conteneurs | Seulement par les ports publiés de l'hôte | Directe, sur tous les ports |
| Ports publiés | Relayés par `pasta` | Relayés par **`rootlessport`** |
| Adresse du client vue par l'application | **Conservée** | **Perdue** (adresse interne) |

> ⚠️ La conservation de l'adresse du client (chapitre 2) ne vaut que pour le mode `pasta` par défaut. Sur un réseau créé, `rootlessport` relaie les connexions et l'application voit une adresse interne. Si l'adresse réelle compte (journaux, filtrage), placez le **point d'entrée** (le *reverse proxy*) sur le réseau par défaut, ou passez en rootful.

> 💡 `host.containers.internal` désigne l'**hôte** depuis un conteneur (équivalent de `host.docker.internal`) ; `podman network connect` / `disconnect` ajoute ou retire un conteneur d'un réseau à chaud.

### 3.3.3. Secrets

Docker ne propose pas de secrets pour un conteneur lancé seul (seulement via Compose). Podman propose des **secrets** à tous les conteneurs, avec `podman secret` :

```bash
printf 'S3cr3t!' | podman secret create db_pwd -       # « - » : lu sur l'entrée standard
podman secret ls --format '{{.Name}} {{.Driver}}'
```

```
db_pwd file
```

Un secret se consomme de **deux façons** :

```bash
# 1. En fichier (par défaut) : /run/secrets/<nom>
podman run --rm --secret db_pwd alpine:3.22 cat /run/secrets/db_pwd

# 2. En variable d'environnement
podman run --rm --secret db_pwd,type=env,target=DB_PASSWORD alpine:3.22 sh -c 'echo $DB_PASSWORD'
```

```
S3cr3t!
S3cr3t!
```

| Mode | Syntaxe | Pour |
|---|---|---|
| Fichier | `--secret nom` (ou `,target=/chemin`, `,uid=`, `,mode=`) | Les images qui lisent un fichier : `POSTGRES_PASSWORD_FILE=/run/secrets/…` |
| Variable | `--secret nom,type=env,target=VAR` | Les applications qui n'acceptent qu'une variable |

Ce qu'apporte un secret par rapport à `-e DB_PASSWORD=…` :

- la valeur n'apparaît **pas** dans `podman inspect` du conteneur, ni dans l'historique du shell ou un script versionné ;
- elle est stockée **une fois** et réutilisée par plusieurs conteneurs ;
- elle peut être changée sans toucher aux définitions des conteneurs.

> ⚠️ Le pilote par défaut (`file`) stocke les secrets **encodés en base64, non chiffrés** (`~/.local/share/containers/storage/secrets/filedriver/secretsdata.json`), et `podman secret inspect --showsecret` les affiche en clair. La protection repose sur les droits du compte. D'autres pilotes (`pass`, `shell`) permettent de s'appuyer sur un coffre. Même limite que les Secrets de Kubernetes (chapitre 7) : un secret **n'est pas** chiffré par défaut.

---

## 3.4. Applications multi-conteneurs

### 3.4.1. Santé, redémarrage et dépendances

**Les contrôles de santé** (*healthchecks*) se définissent dans l'image (`HEALTHCHECK`, format docker) ou au lancement :

```bash
podman run -d --name db --network appnet \
  -e POSTGRES_PASSWORD=x \
  --health-cmd 'pg_isready -U postgres' --health-interval 5s --health-start-period 30s \
  postgres:17-alpine
podman ps --format '{{.Names}} {{.Status}}'
podman healthcheck run db && echo "sain"
```

```
db Up 8 seconds (healthy)
sain
```

Sans démon, **qui** lance le contrôle toutes les 5 secondes ? Podman crée un **minuteur systemd** (*timer*) transitoire par conteneur, qui exécute `podman healthcheck run` :

```bash
systemctl --user list-timers --no-pager | grep -c "$(podman inspect -f '{{.Id}}' db)"
```

```
1
```

Podman peut aussi **agir** quand le conteneur devient malade (`unhealthy`), ce que Docker ne fait pas seul :

| `--health-on-failure` | Action |
|---|---|
| `none` (défaut) | Rien : l'état est seulement affiché |
| `kill` | Tuer le conteneur |
| `restart` | Redémarrer le conteneur |
| `stop` | Arrêter le conteneur |

**Le redémarrage** (`--restart`) fonctionne comme chez Docker (`no`, `on-failure[:n]`, `always`, `unless-stopped`), mais c'est **`conmon`** qui relance le conteneur quand son processus s'arrête :

```bash
podman run -d --name r --restart always alpine:3.22 sh -c 'sleep 3; exit 1'
sleep 12; podman inspect r --format 'redémarrages : {{.RestartCount}}'
```

```
redémarrages : 3
```

> ⚠️ **Au redémarrage de la machine**, aucun démon ne relance les conteneurs `--restart always`. Il faut le service `podman-restart.service` (désactivé par défaut : `systemctl --user enable podman-restart.service` + *linger*), ou mieux, une unité **Quadlet** (chapitre 4).

**Les dépendances** : `--requires db` démarre `db` avant le conteneur (et interdit de supprimer `db` tant que le conteneur dépendant existe). Cela garantit l'**ordre de démarrage**, pas que la base est **prête** : pour cela, il faut un contrôle de santé (ou une application qui réessaie).

### 3.4.2. `podman compose`

`podman compose` n'implémente pas Compose lui-même : il **délègue** à un fournisseur (*provider*), et l'annonce :

```
>>>> Executing external compose provider "/usr/libexec/docker/cli-plugins/docker-compose". Please see podman-compose(1) for how to disable this message. <<<<
```

| Fournisseur | Fonctionnement | Particularités |
|---|---|---|
| **`docker-compose`** (greffon Docker Compose v2) | Parle à l'**API Docker** de Podman, par le socket | Comportement identique à Docker ; nécessite `podman.socket` actif |
| **`podman-compose`** (Python) | Traduit le fichier en commandes `podman` | Pas de socket ; crée un **pod** par projet ; quelques options Compose non prises en charge |

Le choix suit l'ordre : variable `PODMAN_COMPOSE_PROVIDER`, réglage `compose_providers` de `containers.conf`, puis `docker-compose` s'il est installé, sinon `podman-compose`. Dans le labo, les deux sont installés.

```bash
cd ~/demos/03
cat compose.yaml
```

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
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "app", "-d", "app"]
      interval: 5s
      retries: 10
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
      db:
        condition: service_healthy
volumes:
  db-data:
```

```bash
podman compose up -d
```

```
Cannot connect to the Docker daemon at unix:///run/user/1000/podman/podman.sock. Is the docker daemon running?
Error: executing /usr/libexec/docker/cli-plugins/docker-compose up -d: exit status 1
```

Le greffon Docker Compose a besoin de l'**API** : on active le socket (chapitre 2).

```bash
systemctl --user enable --now podman.socket
podman compose up -d
```

```
 Container 03-db-1  Waiting
 Container 03-db-1  Healthy
 Container 03-api-1  Starting
 Container 03-api-1  Started
```

```bash
curl -s 127.0.0.1:3000/items; echo
podman compose down -v
```

```
[]
```

Avec l'autre fournisseur, sans socket :

```bash
PODMAN_COMPOSE_PROVIDER=podman-compose podman compose up -d
podman ps --format '{{.Names}} {{.Status}}'
podman pod ls --format '{{.Name}} {{.Status}} {{.NumberOfContainers}}'
podman-compose down -v
```

```
03_db_1 Up 26 seconds (healthy)
03_api_1 Up 26 seconds
pod_03 Running 2
```

> ⚠️ `podman-compose` a démarré `api` **en même temps** que `db` (même âge) : la condition `service_healthy` n'a pas été attendue, contrairement au greffon `docker-compose` (`Waiting` → `Healthy` → `Starting`). Une application qui ne sait pas réessayer sa connexion à la base doit être protégée autrement (redémarrage, ordre de lancement).

> 💡 Les noms diffèrent (`03-db-1` avec le greffon Docker, `03_db_1` avec `podman-compose`), et `podman-compose` regroupe les conteneurs du projet dans un **pod** `pod_03` : la notion centrale du chapitre 4. Pour un usage durable (démarrage au boot, mises à jour), Podman oriente vers **Quadlet** et `podman kube play` plutôt que vers Compose.

### 3.4.3. Podman Desktop et `podman machine` (Windows, macOS)

Les conteneurs Linux ont besoin d'un **noyau Linux**. Sur Windows et macOS, Podman crée donc une **machine virtuelle** Linux, comme Docker Desktop :

```
    Poste Windows / macOS                       VM Linux (podman machine)
  ┌──────────────────────────┐   API (SSH,  ┌─────────────────────────────┐
  │ podman (client distant)  │───socket)───▶│ Fedora CoreOS                │
  │ Podman Desktop (GUI)     │              │  podman, conmon, crun        │
  └──────────────────────────┘              │  conteneurs                  │
                                             └─────────────────────────────┘
```

| Commande | Rôle |
|---|---|
| `podman machine init` | Crée la VM (WSL 2 ou Hyper-V sous Windows, Apple Hypervisor / libkrun sous macOS) |
| `podman machine start` / `stop` | Démarre / arrête la VM |
| `podman machine set --rootful` | Bascule la VM en mode rootful (ports < 1024, compatibilité maximale) |
| `podman machine ssh` | Ouvre un shell dans la VM |
| `podman machine ls` | Liste les VM |

Sur le poste, la commande `podman` est un **client distant** : chaque commande est envoyée à l'API de Podman dans la VM (`podman --remote`, `podman system connection ls`).

**Podman Desktop** est l'interface graphique (libre, Apache 2.0) : gestion des conteneurs, images, pods et volumes, création de la machine, extensions (Compose, **Kind** et **Minikube** pour un cluster Kubernetes local, connexion à un cluster distant). Il peut aussi piloter **Docker** si celui-ci est installé.

> 💡 Pour les équipes qui quittent Docker Desktop (licence payante dans les grandes entreprises), Podman Desktop est l'alternative la plus directe. Les volumes montés depuis l'hôte traversent la frontière de la VM : prévoir des performances moindres qu'en Linux natif, comme avec Docker Desktop.

---

## Résumé

| Notion | À retenir |
|---|---|
| CLI | Identique à Docker ; `podman-docker` fournit une commande `docker` qui appelle Podman |
| Noms courts | Résolus par `registries.conf` : alias, liste de recherche, question interactive. En production : **noms complets** |
| `podman build` | Format **OCI** par défaut : `HEALTHCHECK` ignoré. `--format docker` pour le conserver |
| Buildah | Construction pas à pas, en shell, sans démon ; `buildah mount` pour les images minimales |
| Skopeo | Travaille sur les registres sans télécharger : `inspect`, `list-tags`, `copy`, `sync` |
| Volumes | Comme Docker ; `export` / `import` ; options `:U`, `:Z`, `idmap` |
| NFS | Volume `type=nfs` (`device=serveur:/chemin`) en **rootful** seulement ; en rootless : montage par l'administrateur + *bind mount* ; `root_squash` |
| Réseaux | Réseau par défaut **sans DNS** ; réseau créé = DNS (aardvark-dns) ; en rootless, ports relayés par `rootlessport` (adresse du client perdue) |
| Secrets | `podman secret`, en fichier (`/run/secrets/`) ou en variable ; encodés, **pas chiffrés** |
| Santé | `--health-*`, minuteur systemd, `--health-on-failure restart` |
| Redémarrage | `--restart` assuré par `conmon` ; au boot : systemd (Quadlet, chapitre 4) |
| Compose | `podman compose` délègue à `docker-compose` (via le **socket**) ou à `podman-compose` (pod par projet) |
| Windows / macOS | `podman machine` (VM Linux) + Podman Desktop |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Nom court** (*short name*) | Nom d'image sans registre (`nginx`), résolu par la configuration de Podman |
| **`registries.conf`** | Configuration des registres : recherche des noms courts, miroirs, registres non sécurisés ou bloqués |
| **Alias de nom court** | Correspondance fixe d'un nom court vers un nom complet (`shortnames.conf`) |
| **Format OCI / Docker v2** | Deux formats d'images presque identiques ; seul le second connaît `HEALTHCHECK` |
| **Buildah** | Outil de construction d'images, utilisé par `podman build` ou seul, en commandes shell |
| **Skopeo** | Outil de manipulation d'images dans les registres, sans les télécharger |
| **Transport** | Préfixe désignant l'emplacement d'une image pour Skopeo (`docker://`, `oci:`, `containers-storage:`) |
| **NFS** | *Network File System* : partage de fichiers par le réseau ; monté par root (`mount.nfs`) |
| **`root_squash`** | Option d'un export NFS (par défaut) : le root d'un client est traité comme `nobody` (65534) sur le serveur |
| **netavark** | Gestionnaire de réseaux de Podman 5 |
| **aardvark-dns** | Serveur DNS des réseaux Podman : résout les noms des conteneurs |
| ***rootless netns*** | Namespace réseau partagé par les conteneurs rootless d'un utilisateur reliés à des réseaux créés |
| **`rootlessport`** | Processus qui relaie les ports publiés vers les réseaux créés, en rootless |
| **Secret** | Donnée sensible stockée par Podman et injectée en fichier ou en variable |
| **Fournisseur Compose** | Programme auquel `podman compose` délègue : `docker-compose` ou `podman-compose` |
| **`podman machine`** | VM Linux qui exécute Podman sur Windows et macOS |

---

## Travaux pratiques

> Sur **`cp1`** (sauf mention contraire), en tant que `vagrant`. Solutions : [Exercices/03_PodmanAuQuotidien.md](Exercices/03_PodmanAuQuotidien.md).

### TP 1 — Comme Docker

1. Lancez `docker run --rm alpine:3.22 id`. Quel programme s'exécute réellement ? Sous quel utilisateur de l'hôte tourne le conteneur ?
2. Tirez `nginx:1.28-alpine`. D'après la sortie, comment le nom court a-t-il été résolu ? Où se trouve la règle utilisée ?
3. Créez `~/.config/containers/registries.conf.d/99-tp.conf` qui définit `unqualified-search-registries = ["quay.io", "docker.io"]`, puis tirez `redis:8-alpine` dans un terminal interactif. Que se passe-t-il ? Quel est le risque d'une telle configuration dans un script ? Supprimez le fichier.
4. Lancez deux fois `podman run -d --name web -p 8090:80 nginx:1.28-alpine`. Que se passe-t-il la seconde fois ? Quelle option propre à Podman l'évite ?

### TP 2 — Conteneuriser `livre-dor` avec Podman (TP 3.1)

L'application `livre-dor` (Python/Flask) est dans `~/demos/apps/livre-dor/` (fiche technique : `README.md`).

1. Écrivez un `Containerfile` (image de base `python:3.13-slim`) avec un `HEALTHCHECK` qui interroge l'application. Attention : l'image n'a ni `curl` ni `wget`.
2. Construisez l'image `livre-dor:1.0`. Vérifiez que le contrôle de santé est bien dans l'image ; sinon, corrigez.
3. Lancez-la sur le port 8081 et vérifiez l'état de santé (`podman ps`, `podman healthcheck run`).
4. Publiez l'image dans le registre du labo sous `cp1:5000/<votre-prénom>/livre-dor:1.0`, puis lancez-la depuis **`node1`**.

### TP 3 — Buildah et Skopeo

1. Sans télécharger l'image, trouvez l'utilisateur, le port exposé et le volume de `docker.io/library/redis:8-alpine`. Quelles étiquettes `8.*` sont disponibles ?
2. Copiez `docker.io/library/nginx:1.28-alpine` vers `cp1:5000/nginx:1.28-alpine` **sans** passer par le magasin local. Comparez les digests de la source et de la copie. Pourquoi peuvent-ils différer ?
3. Avec Buildah seul (sans Containerfile), construisez `localhost/bonjour:1.0` : base `alpine:3.22`, un fichier `/bonjour.txt`, un utilisateur non root (`--user 1000`), et une commande par défaut qui affiche le fichier. Vérifiez avec `podman run`.

### TP 4 — Réseaux, volumes et secrets

1. Lancez PostgreSQL (`postgres:17-alpine`) nommé `pg` sur le réseau par défaut, puis essayez de vous y connecter depuis un autre conteneur avec `pg_isready -h pg`. Corrigez avec un réseau créé.
2. Créez un secret `pg-mdp` et utilisez-le pour le mot de passe PostgreSQL **en fichier** (`POSTGRES_PASSWORD_FILE`). Vérifiez que la valeur n'apparaît pas dans `podman inspect pg`.
3. Ajoutez un contrôle de santé (`pg_isready`) au lancement de `pg`. Combien de temps faut-il pour que l'état devienne `healthy` ?
4. Le volume de données de `pg` : sauvegardez-le avec `podman volume export`, supprimez tout, restaurez-le dans un nouveau volume, et vérifiez qu'une table créée avant la sauvegarde est toujours là.

### TP 5 — `podman compose`

1. Écrivez un `compose.yaml` pour `livre-dor` (image du TP 2, port 8081) et un second service `livre-dor` avec un autre titre (`APP_TITLE`) sur le port 8082.
2. Démarrez-le avec `podman-compose`, puis avec le greffon `docker-compose`. Quelles différences observez-vous (noms, pod, prérequis) ?

### Exercice d'application

> **[Boutique](exercices/03_PodmanQuotidien/boutique/README.md)** : déployer une application 3 tiers (PostgreSQL, API Node.js, frontend nginx) avec Podman : construction et publication de l'image du frontend, réseau, volume, secret, contrôles de santé. Corrigé : [exercices/solutions/03_PodmanQuotidien/boutique/](exercices/solutions/03_PodmanQuotidien/boutique/README.md).

---

➡️ **Chapitre suivant** : [4. Pods et intégration systemd](04_PodsEtSystemd.md)
