# Chapitre 2 — Podman : architecture et rootless

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - expliquer le modèle **sans démon** de Podman (*fork/exec*, `conmon`) et ses conséquences ;
> - situer les **magasins** d'images et de conteneurs (rootful, rootless) et les **fichiers de configuration** de Podman ;
> - activer l'**API REST** de Podman, compatible Docker, à la demande ;
> - expliquer le mode **rootless** : *user namespaces*, `/etc/subuid`, `newuidmap`, correspondance des UID ;
> - résoudre les problèmes de **propriété de fichiers** avec `podman unshare`, `:U` et `--userns=keep-id` ;
> - comprendre le **réseau rootless** (`pasta`) et contourner la restriction des **ports privilégiés** ;
> - connaître les **limites** du rootless et les **protections** appliquées aux conteneurs (capabilities, seccomp, AppArmor/SELinux).

> 💡 Prérequis : [chapitre 1](01_RappelsConteneursOCI.md) (namespaces, cgroups, runtimes OCI). Ce chapitre reprend et approfondit la section 14.1 de la formation Docker avancée. Toutes les commandes se lancent sur **`cp1`** en tant que `vagrant`, **sans `sudo`** sauf mention contraire.

---

## Sommaire

- [Podman, un moteur sans démon](#podman-un-moteur-sans-démon)
- [2.1. Architecture sans démon](#21-architecture-sans-démon)
  - [2.1.1. Le modèle fork/exec et `conmon`](#211-le-modèle-forkexec-et-conmon)
  - [2.1.2. Stockage des images et des conteneurs](#212-stockage-des-images-et-des-conteneurs-rootful-rootless)
  - [2.1.3. L'API REST optionnelle](#213-lapi-rest-optionnelle-podman-system-service)
- [2.2. Le mode rootless](#22-le-mode-rootless)
  - [2.2.1. Les user namespaces et `/etc/subuid`](#221-les-user-namespaces-et-etcsubuid-etcsubgid)
  - [2.2.2. `podman unshare` et propriété des fichiers](#222-podman-unshare-et-propriété-des-fichiers)
  - [2.2.3. Réseau rootless et ports privilégiés](#223-réseau-rootless-pasta-et-ports-privilégiés)
  - [2.2.4. Limites du rootless](#224-limites-du-rootless)
- [2.3. Sécurité](#23-sécurité)
  - [2.3.1. SELinux, AppArmor et les options `:z` / `:Z`](#231-selinux-apparmor-et-les-options-de-volume-z--z)
  - [2.3.2. Capabilities, seccomp et `--userns`](#232-capabilities-seccomp-et---userns)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Podman, un moteur sans démon

**Podman** (*Pod Manager*) est un moteur de conteneurs développé par Red Hat et la communauté *containers*. Il est **conforme OCI** (chapitre 1) : il exécute les mêmes images que Docker, avec presque la même ligne de commande. Ce qui change, c'est l'architecture :

| | Docker | Podman |
|---|---|---|
| Démon | `dockerd` + `containerd`, permanents, en root | **Aucun** |
| Privilèges | Root (être dans le groupe `docker` équivaut à être root) | **Rootless** par défaut pour un utilisateur |
| Propriétaire des conteneurs | Le démon | L'**utilisateur** qui les lance |
| Démarrage au boot | Le démon relance les conteneurs (`restart: always`) | **systemd** (Quadlet, chapitre 4) |
| Pods | Non | **Oui** (chapitre 4) |

Podman est le moteur par défaut de RHEL, Fedora et de leurs dérivés ; il est empaqueté dans Debian et Ubuntu. Il fait partie d'une famille d'outils spécialisés qui partagent les mêmes bibliothèques et le même stockage :

| Outil | Rôle | Chapitre |
|---|---|---|
| **Podman** | Exécuter des conteneurs et des pods | 2 à 4 |
| **Buildah** | Construire des images (`podman build` l'utilise en interne) | 3 |
| **Skopeo** | Inspecter et copier des images entre registres, sans démon | 1, 3 |

---

## 2.1. Architecture sans démon

### 2.1.1. Le modèle fork/exec et `conmon`

Avec Docker, la commande `docker` n'est qu'un **client** : elle envoie une requête HTTP au démon `dockerd`, qui fait tout le travail et **possède** les conteneurs.

Avec Podman, la commande `podman run` **fait le travail elle-même** : elle prépare le stockage, le réseau et le bundle OCI, puis lance (*fork/exec*) un petit processus **`conmon`** (*container monitor*), qui lance à son tour le runtime OCI (`crun`). Une fois le conteneur démarré, **`podman` se termine**. Il reste :

- le **processus du conteneur** ;
- son **`conmon`**, un par conteneur, qui garde les descripteurs de sortie (journaux, `podman attach`), attend la fin du processus et enregistre son **code de sortie**.

```
  DOCKER                                     PODMAN

  docker ──HTTP──► dockerd (root, permanent)  podman run ─┐ prépare, puis se termine
                       │                                  │ fork/exec
                   containerd (root)                      ▼
                       │                               conmon ◄── un par conteneur,
                   containerd-shim                        │       propriété de l'utilisateur
                       │                                crun
                     runc                                 │
                       │                                  ▼
                  conteneurs                          conteneur
              (propriété du démon)               (propriété de l'utilisateur)
```

```bash
podman run -d --name web -p 8080:80 nginx:1.28-alpine
ps -o pid,ppid,user,comm -C conmon
```

```
    PID    PPID USER     COMMAND
  12769       1 root     conmon
  59183       1 vagrant  conmon
```

Deux `conmon` : celui du registre du labo, lancé par **root** (Podman rootful, voir 2.1.2), et celui de notre `web`, lancé par **`vagrant`**. Tous deux ont pour parent le PID 1 : `podman` s'est terminé, ils ont été rattachés à systemd.

**Pas de démon** :

```bash
systemctl --user is-active podman.socket
pgrep -a podman || echo "aucun processus podman"
```

```
inactive
aucun processus podman
```

**Rangement par systemd** : chaque conteneur rootless est rangé dans deux *scopes* systemd de la session de l'utilisateur, l'un pour `conmon`, l'autre pour le conteneur.

```bash
systemd-cgls --user-unit | grep -E 'libpod|nginx' | head -5
```

```
├─libpod-conmon-f8928a61ae97….scope
│ └─59183 /usr/bin/conmon --api-version 1 -c f8928a61ae97… -r /usr/bin/crun …
├─libpod-f8928a61ae97….scope
│ └─container
│   ├─59185 nginx: master process nginx -g daemon off;
```

| Conséquence | Détail |
|---|---|
| **Pas de point unique de défaillance** | Il n'y a pas de démon à redémarrer ou à mettre à jour : une mise à jour de Podman n'interrompt aucun conteneur. |
| **Pas de processus root permanent** | Rien n'écoute en root sur un socket ; chaque conteneur appartient à son utilisateur. |
| **Traçabilité** | Les journaux d'audit et `ps` montrent le **vrai** utilisateur, pas `root` (démon). |
| **Pas de relance automatique au boot** | Sans démon, ce rôle revient à **systemd** (Quadlet, chapitre 4). |
| **État sur disque** | L'état des conteneurs est dans une base SQLite du magasin ; chaque commande `podman` la relit. |

> 📌 **À retenir** : Docker = un **démon** root qui possède tout. Podman = une **commande** qui crée le conteneur et s'efface, en laissant un `conmon` par conteneur. Le rootless, l'intégration systemd et l'absence de point unique de défaillance en découlent.

### 2.1.2. Stockage des images et des conteneurs (rootful, rootless)

Sans démon central, **chaque utilisateur a son propre magasin** :

| | Rootful (`sudo podman`) | Rootless (`podman`) |
|---|---|---|
| Images et couches (*graphroot*) | `/var/lib/containers/storage` | `~/.local/share/containers/storage` |
| État d'exécution (*runroot*) | `/run/containers/storage` | `/run/user/<UID>/containers` |
| Volumes | `/var/lib/containers/storage/volumes` | `~/.local/share/containers/storage/volumes` |
| Pilote de stockage | `overlay` | `overlay` natif (noyau ≥ 5.13), sinon `fuse-overlayfs` |

```bash
podman info --format 'graphRoot={{.Store.GraphRoot}}
runRoot={{.Store.RunRoot}}
driver={{.Store.GraphDriverName}}'
sudo podman info --format 'graphRoot={{.Store.GraphRoot}} driver={{.Store.GraphDriverName}}'
```

```
graphRoot=/home/vagrant/.local/share/containers/storage
runRoot=/run/user/1000/containers
driver=overlay
graphRoot=/var/lib/containers/storage driver=overlay
```

Les deux magasins sont **indépendants** : une image tirée par `vagrant` n'existe pas pour root, et inversement.

```bash
podman ps --format '{{.Names}} {{.Ports}}'
sudo podman ps --format '{{.Names}} {{.Ports}}'
sudo podman images --format '{{.Repository}}:{{.Tag}}'
```

```
web 0.0.0.0:8080->80/tcp
registry 0.0.0.0:5000->5000/tcp
docker.io/library/registry:3
```

> 💡 Pour copier une image d'un magasin à l'autre sans registre : `podman save image | sudo podman load` (ou `podman image scp`, qui s'appuie sur une connexion SSH).

> ⚠️ Le magasin rootless est dans le **répertoire personnel** : prévoyez de la place dans `/home` (2,1 Go sur `cp1` après le provisionnement), et évitez les répertoires personnels sur **NFS**, mal supportés par le stockage en couches.

**Fichiers de configuration** : Podman lit ses réglages à trois niveaux, du plus général au plus particulier ; un niveau surcharge le précédent.

| Fichier | Rôle | Valeurs par défaut (paquet) | Système | Utilisateur |
|---|---|---|---|---|
| `containers.conf` | Moteur : runtime, réseau, journaux, capabilities par défaut… | `/usr/share/containers/` | `/etc/containers/` | `~/.config/containers/` |
| `storage.conf` | Stockage : pilote, emplacements | `/usr/share/containers/` | `/etc/containers/` | `~/.config/containers/` |
| `registries.conf` (+ `.d/`) | Registres, miroirs, noms courts (chapitre 3) | — | `/etc/containers/` | `~/.config/containers/` |
| `policy.json` | Politique de signature des images | — | `/etc/containers/` | `~/.config/containers/` |
| `seccomp.json` | Profil seccomp par défaut (2.3.2) | `/usr/share/containers/` | — | — |

> 💡 Ces fichiers sont **communs** à Podman, Buildah, Skopeo et CRI-O : une fois un miroir de registre configuré, tous les outils l'utilisent. C'est ce que fait le labo dans `/etc/containers/registries.conf.d/50-formation.conf`.

### 2.1.3. L'API REST optionnelle (`podman system service`)

Podman n'a pas besoin de démon, mais certains outils **parlent l'API Docker** : `docker compose`, Testcontainers, des intégrations d'IDE, des outils de supervision. Podman peut fournir **à la demande** une API REST qui comprend :

- l'**API Docker** (`/containers/json`, `/images/json`…), pour la compatibilité ;
- l'**API libpod** (`/v5.0.0/libpod/…`), plus riche (pods, Quadlet…).

Le plus simple est l'**activation par socket** de systemd : systemd écoute sur le socket et ne lance le service qu'à la première requête ; le service s'arrête de lui-même après une période d'inactivité.

```bash
systemctl --user start podman.socket              # enable --now pour l'activer au démarrage
ls -l /run/user/1000/podman/podman.sock

# API compatible Docker
curl -s --unix-socket /run/user/1000/podman/podman.sock http://d/version \
  | jq '{Version, ApiVersion, Components: [.Components[].Name]}'
curl -s --unix-socket /run/user/1000/podman/podman.sock http://d/containers/json \
  | jq '.[] | {Names, Image, State}'
```

```
srw-rw---- 1 vagrant vagrant 0 Dec 14 10:53 /run/user/1000/podman/podman.sock
{
  "Version": "5.4.2",
  "ApiVersion": "1.41",
  "Components": ["Podman Engine", "Conmon", "OCI Runtime (crun)"]
}
{
  "Names": ["/web"],
  "Image": "docker.io/library/nginx:1.28-alpine",
  "State": "running"
}
```

Pendant les requêtes, un processus `podman system service` apparaît, puis disparaît :

```bash
pgrep -a podman
systemctl --user stop podman.socket podman.service
```

```
59548 /usr/bin/podman --log-level=info system service
```

> 💡 Pour qu'un outil Docker utilise Podman : `export DOCKER_HOST=unix:///run/user/$(id -u)/podman/podman.sock`. Le socket appartient à l'utilisateur (`srw-rw----`) : l'API rootless ne donne **aucun** privilège supplémentaire, contrairement à `/var/run/docker.sock`.

> 💡 Le paquet **`podman-docker`**, installé dans le labo, fournit une commande `docker` qui n'est qu'un script : `exec /usr/bin/podman "$@"`. Ce n'est **pas** le client Docker, et il ne passe pas par l'API.

---

## 2.2. Le mode rootless

### 2.2.1. Les user namespaces et `/etc/subuid`, `/etc/subgid`

Le principe a été vu au chapitre 1 : le **namespace user** traduit les UID du conteneur en UID de l'hôte. Encore faut-il que l'utilisateur ait le **droit** d'utiliser plusieurs UID : un conteneur a besoin de root (0), mais aussi des utilisateurs de l'image (`nginx` = 101, `postgres` = 70, `carnet` = 1000…).

Ces UID supplémentaires sont **délégués** par l'administrateur dans deux fichiers :

```bash
cat /etc/subuid /etc/subgid
```

```
vagrant:100000:65536
vagrant:100000:65536
```

`vagrant` dispose de **65 536** UID (et GID) **subordonnés**, de 100000 à 165535. Ces plages ne doivent pas se chevaucher entre utilisateurs. Sur Debian et Ubuntu, `adduser` les attribue automatiquement à la création d'un compte ; sinon : `usermod --add-subuids 100000-165535 --add-subgids 100000-165535 <utilisateur>`.

Un utilisateur ordinaire n'a pas le droit d'écrire une table de correspondance contenant des UID qui ne sont pas les siens : ce sont deux petits binaires **setuid root** (paquet `uidmap`) qui le font pour lui, après avoir vérifié `/etc/subuid` :

```bash
ls -l /usr/bin/newuidmap /usr/bin/newgidmap
```

```
-rwsr-xr-x 1 root root 59488 Nov 17 10:10 /usr/bin/newuidmap
-rwsr-xr-x 1 root root 63584 Nov 17 10:10 /usr/bin/newgidmap
```

La table obtenue :

```bash
podman unshare cat /proc/self/uid_map
```

```
         0       1000          1
         1     100000      65536
```

| UID dans le conteneur | UID sur l'hôte | Signification |
|---|---|---|
| 0 | 1000 | root du conteneur = `vagrant` |
| 1 → 65536 | 100000 → 165535 | les autres utilisateurs du conteneur, sur des UID anonymes |

Formule : **UID hôte = 100000 + UID conteneur − 1** (pour UID conteneur ≥ 1).

`podman top` affiche les deux points de vue : `USER` (dans le conteneur) et `HUSER` (*host user*, sur l'hôte).

```bash
podman top web user huser pid args
ps -o user,pid,args -C nginx | head -3
```

```
USER        HUSER       PID         COMMAND
root        1000        1           nginx: master process nginx -g daemon off;
nginx       100100      25          nginx: worker process
nginx       100100      26          nginx: worker process
USER         PID COMMAND
vagrant    59185 nginx: master process nginx -g daemon off;
100100     59230 nginx: worker process
```

Le processus maître (root dans le conteneur) est `vagrant` sur l'hôte ; les *workers* (`nginx`, UID 101) sont l'UID **100100** (100000 + 101 − 1), qui n'appartient à personne.

> 📌 **À retenir** : en rootless, le pire que puisse obtenir un processus qui s'échappe du conteneur, ce sont les droits de **votre** compte, et le plus souvent ceux d'un UID **anonyme** sans aucun fichier.

### 2.2.2. `podman unshare` et propriété des fichiers

La traduction des UID a une conséquence directe sur les **montages de dossiers de l'hôte** (*bind mounts*) : un fichier créé dans le conteneur par un utilisateur non root appartient, sur l'hôte, à un UID subordonné.

```bash
mkdir -p ~/partage
podman run --rm -v ~/partage:/p alpine:3.22 sh -c '
  touch /p/root.txt                          # créé par root du conteneur
  mkdir /p/d && touch /p/d/f
  chown -R 101:101 /p/d && chmod 700 /p/d'   # donné à l'UID 101 du conteneur
ls -ln ~/partage
```

```
total 4
drwx------ 2 100100 100100 4096 Dec 14 10:54 d
-rw-r--r-- 1   1000   1000    0 Dec 14 10:54 root.txt
```

Le dossier `d` est dans **votre** répertoire, mais vous ne pouvez plus le supprimer :

```bash
rm -rf ~/partage
```

```
rm: cannot remove '/home/vagrant/partage/d': Permission denied
```

**`podman unshare`** exécute une commande **dans le namespace user** de Podman, où vous êtes root et où les UID subordonnés sont les vôtres :

```bash
podman unshare id
podman unshare ls -ln ~/partage          # mêmes fichiers, vus comme le conteneur les voit
podman unshare rm -rf ~/partage          # autorisé
```

```
uid=0(root) gid=0(root) groups=0(root),65534(nogroup)
total 4
drwx------ 2 101 101 4096 Dec 14 10:54 d
-rw-r--r-- 1   0   0    0 Dec 14 10:54 root.txt
```

Le problème inverse est le plus courant : un dossier de l'hôte, qui vous appartient, est **monté dans un conteneur dont l'application ne tourne pas en root**. Elle n'y peut pas écrire : votre UID 1000 est **root** dans le conteneur, pas l'UID de l'application. Trois solutions :

| Solution | Commande | Effet sur l'hôte |
|---|---|---|
| Donner le dossier à l'UID **du conteneur** | `podman unshare chown 101:101 ~/donnees` | Le dossier appartient à 100100 |
| Option **`:U`** du volume | `-v ~/donnees:/data:U` | Podman fait ce `chown` (récursif) à chaque démarrage |
| Garder **votre** UID dans le conteneur | `--userns=keep-id` | Votre UID 1000 devient l'UID 1000 du conteneur : les fichiers restent à vous |

```bash
podman run --rm --userns=keep-id alpine:3.22 id
podman run --rm --userns=keep-id alpine:3.22 cat /proc/self/uid_map
```

```
uid=1000(vagrant) gid=1000(vagrant) groups=1000(vagrant)
         0          1       1000
      1000          0          1
      1001       1001      64536
```

Avec `keep-id`, la table est réorganisée : l'UID 1000 du conteneur est **vous** (UID 0 du namespace de Podman, c'est-à-dire 1000 sur l'hôte), et Podman lance le conteneur sous cet UID. C'est l'option idéale en **développement** (dossier de code monté et modifié des deux côtés).

> ⚠️ Les **volumes nommés** (`-v donnees:/data`) n'ont pas ce problème : Podman les crée avec le bon propriétaire, en copiant les droits du dossier de l'image. Les difficultés ne concernent que les dossiers **de l'hôte** montés directement.

> 💡 Sur un système avec **SELinux** (RHEL, Fedora), un dossier monté doit en plus être étiqueté : options `:z` ou `:Z` (2.3.1).

### 2.2.3. Réseau rootless (`pasta`) et ports privilégiés

Un utilisateur ordinaire ne peut pas créer d'interface réseau sur l'hôte, ni de pont, ni de règle de pare-feu. Podman rootless confie donc le réseau à un programme en **espace utilisateur** : **`pasta`** (du projet *passt*), par défaut depuis Podman 5. Son prédécesseur, `slirp4netns`, reste disponible (`--network slirp4netns`).

```bash
podman info --format '{{.Host.RootlessNetworkCmd}}'
podman run --rm alpine:3.22 ip -4 addr show | grep -E 'inet'
ip -4 addr show eth1 | grep inet
```

```
pasta
    inet 127.0.0.1/8 scope host lo
    inet 10.0.2.15/24 brd 10.0.2.255 scope global noprefixroute eth0
    inet 192.168.56.121/24 brd 192.168.56.255 scope global eth1
```

Particularité de `pasta` : le conteneur reçoit **une copie de l'adresse de l'hôte** (ici 10.0.2.15, celle de l'interface par défaut). `pasta` traduit les paquets entre le namespace réseau du conteneur et des sockets ordinaires de l'hôte. Pour publier un port (`-p 8080:80`), c'est `pasta` qui ouvre le port 8080 **sur l'hôte**, avec les droits de `vagrant`.

| | `slirp4netns` | `pasta` |
|---|---|---|
| Défaut | Podman 4 et antérieur | **Podman 5** |
| Adresse du conteneur | Réseau privé (10.0.2.100) | Copie de celle de l'hôte |
| Adresse source vue par l'application | Une adresse interne (10.0.2.100) : **perdue** | Celle du **vrai client** |
| Performances | Moyennes | Meilleures |

Le second point compte pour les journaux et le filtrage par adresse. Avec un client sur `node1` :

```bash
# sur node1
curl -s -o /dev/null -w '%{http_code}\n' http://cp1:8080/
# sur cp1
podman logs web | tail -1
```

```
200
192.168.56.122 - - [14/Dec/2026:10:55:09 +0000] "GET / HTTP/1.1" 200 615 "-" "curl/8.14.1" "-"
```

> ⚠️ **`localhost` et IPv6** : sur l'hôte, `localhost` se résout d'abord en `::1` (IPv6), et `pasta` relaie aussi l'IPv6 vers le conteneur. Une application qui n'écoute qu'en **IPv4** (`0.0.0.0`) refuse alors la connexion : `curl localhost:8081` échoue (`000`, *connection reset*) alors que `curl 127.0.0.1:8081` fonctionne. Testez avec `127.0.0.1`, ou faites écouter l'application sur `::` (IPv4 et IPv6).

**Les ports privilégiés.** Le noyau réserve les ports inférieurs à `net.ipv4.ip_unprivileged_port_start` (**1024** par défaut) aux processus privilégiés. `pasta` étant un processus de `vagrant` :

```bash
podman run -d --name p800 -p 800:80 nginx:1.28-alpine
```

```
Error: pasta failed with exit code 1:
Failed to bind port 800 (Permission denied) for option '-t 800-800:80-80'
```

> ⚠️ Le conteneur reste dans l'état **`Created`** : supprimez-le (`podman rm p800`) avant de réessayer.

| Solution | Mise en œuvre | Inconvénient |
|---|---|---|
| Port **haut** | `-p 8080:80` | L'adresse publique change |
| **Abaisser le seuil** | `sysctl net.ipv4.ip_unprivileged_port_start=80` (persistant dans `/etc/sysctl.d/`) | Réglage **global** : tous les utilisateurs en profitent |
| **Redirection** sur l'hôte | Règle de pare-feu 80 → 8080, ou proxy inverse | Une pièce de plus |
| **Rootful** | `sudo podman run -p 80:80 …` | On renonce au rootless |

> 💡 **Dans** le conteneur, le seuil vaut aussi 1024 (il est propre à chaque namespace réseau), mais **root** du conteneur possède `CAP_NET_BIND_SERVICE` et peut écouter sur le port 80. Un utilisateur **non root** du conteneur, lui, ne le peut pas : c'est pourquoi les images « non privilégiées » (`nginx-unprivileged`, Bitnami…) écoutent sur 8080.
>
> ```bash
> podman run --rm alpine:3.22 cat /proc/sys/net/ipv4/ip_unprivileged_port_start    # 1024
> podman run --rm --user 1000 alpine:3.22 nc -l -p 80                              # nc: bind: Permission denied
> ```

> 💡 Dans le labo, les ports 80 et 443 de chaque nœud sont de toute façon pris par Traefik (k3s). Les démos et exercices Podman publient sur des ports ≥ 8000.

**Réseaux définis** : `podman network create` fonctionne aussi en rootless. Les conteneurs d'un même réseau se joignent par leur nom (DNS `aardvark-dns`). Ce réseau vit dans un namespace réseau **propre à l'utilisateur** (*rootless netns*), relié à l'extérieur par `pasta`. Détails au chapitre 3.

### 2.2.4. Limites du rootless

| Limite | Cause | Contournement |
|---|---|---|
| Ports < 1024 | Seuil du noyau | 2.2.3 |
| Limites d'E/S disque (`--device-read-bps`…) | Contrôleur `io` non délégué par systemd (seulement `cpu`, `memory`, `pids`) | Délégation systemd (`Delegate=`) ou rootful |
| Pas de création de périphériques (`mknod`), pas de modification de l'heure, du noyau | Root du conteneur sans privilège réel sur l'hôte | Rootful, si vraiment nécessaire |
| Conteneurs arrêtés à la déconnexion | systemd arrête la session de l'utilisateur | `loginctl enable-linger <utilisateur>` |
| Pas de relance au démarrage | Pas de démon | Quadlet + *linger* (chapitre 4) |
| Magasin dans `$HOME` | Un magasin par utilisateur | Prévoir l'espace ; pas de `$HOME` sur NFS |
| Fichiers à des UID anonymes dans les dossiers montés | Traduction des UID | `podman unshare`, `:U`, `--userns=keep-id` |
| Chacun ne voit que ses conteneurs | Magasins séparés | C'est voulu ; l'administrateur utilise `sudo -u` ou `machinectl` |
| `ping` | Socket ICMP réservé | Autorisé par `net.ipv4.ping_group_range` (ouvert par défaut sur Debian 13) |

```bash
loginctl show-user vagrant -p Linger
podman run --rm alpine:3.22 sh -c 'mknod /tmp/n c 1 3'
```

```
Linger=yes
mknod: /tmp/n: Operation not permitted
```

> 📌 **À retenir** : le rootless convient à la très grande majorité des services (web, API, bases de données, files de messages). Il bloque ce qui exige un **vrai** root sur l'hôte : ports bas sans réglage, périphériques, réglages du noyau. Pour ces cas, Podman rootful reste disponible, sans démon.

---

## 2.3. Sécurité

### 2.3.1. SELinux, AppArmor et les options de volume `:z` / `:Z`

Les modules de sécurité Linux (*LSM*) ajoutent un **contrôle d'accès obligatoire** (*MAC*) : même root ne peut pas faire ce que la politique interdit.

| | **SELinux** | **AppArmor** |
|---|---|---|
| Distributions | RHEL, Fedora, CentOS, Rocky, Alma | Debian, Ubuntu, SUSE |
| Principe | Étiquettes sur les processus et les fichiers | Profils par programme (chemins autorisés) |
| Conteneurs Podman | Processus `container_t`, fichiers `container_file_t`, catégories MCS uniques par conteneur | Profil `containers-default-<version>` (rootful) |

Sur `cp1` (Debian), AppArmor est actif. Il est appliqué aux conteneurs **rootful** ; en rootless, un utilisateur ne peut pas charger de profil, et l'isolation repose sur le namespace user :

```bash
sudo podman run --rm alpine:3.22 cat /proc/self/attr/current
podman run --rm alpine:3.22 cat /proc/self/attr/current
```

```
containers-default-0.62.2 (enforce)
crun (unconfined)
```

**Volumes et SELinux** : sur un système SELinux, un dossier de l'hôte monté dans un conteneur garde son étiquette d'origine (`user_home_t`…) : le conteneur (`container_t`) ne peut **pas** y accéder, même avec les bons droits Unix. Il faut le **réétiqueter** :

| Option | Étiquette appliquée | Usage |
|---|---|---|
| `:z` (minuscule) | Partagée (`container_file_t`, sans catégorie) | Dossier partagé par **plusieurs** conteneurs |
| `:Z` (majuscule) | Privée (`container_file_t` + catégories MCS du conteneur) | Dossier réservé à **un** conteneur |

```bash
# Sur RHEL / Fedora
podman run -v ~/donnees:/data:Z …
```

> ⚠️ Ne réétiquetez **jamais** un dossier système (`/home`, `/etc`, `/usr`) avec `:Z` : vous casseriez l'accès des autres programmes. Sur Debian/Ubuntu (AppArmor), `:z` et `:Z` sont acceptés et **sans effet** : les fichiers de cours peuvent donc les utiliser sans les rendre incompatibles.

### 2.3.2. Capabilities, seccomp et `--userns`

Même dans un namespace user, Podman restreint le root du conteneur.

**Capabilities.** Podman accorde par défaut **11** capabilities, moins que Docker (14 : Docker ajoute `CAP_MKNOD`, `CAP_NET_RAW`, `CAP_AUDIT_WRITE`) :

```bash
podman info --format '{{.Host.Security.DefaultCapabilities}}'
/usr/sbin/capsh --decode=$(podman run --rm alpine:3.22 awk '/CapEff/{print $2}' /proc/self/status)
```

```
CAP_CHOWN,CAP_DAC_OVERRIDE,CAP_FOWNER,CAP_FSETID,CAP_KILL,CAP_NET_BIND_SERVICE,CAP_SETFCAP,CAP_SETGID,CAP_SETPCAP,CAP_SETUID,CAP_SYS_CHROOT
0x00000000800405fb=cap_chown,cap_dac_override,cap_fowner,cap_fsetid,cap_kill,cap_setgid,cap_setuid,cap_setpcap,cap_net_bind_service,cap_sys_chroot,cap_setfcap
```

> 💡 En rootless, ces capabilities ne valent **que dans le namespace user** du conteneur : `CAP_CHOWN` permet de changer le propriétaire d'un fichier… vers un UID de la plage subordonnée, jamais vers root de l'hôte.

On en retire toujours le plus possible :

```bash
podman run --rm --cap-drop all alpine:3.22 sh -c 'chown 1 /etc/hostname'
```

```
chown: /etc/hostname: Operation not permitted
```

**seccomp** filtre les **appels système**. Podman applique le profil `/usr/share/containers/seccomp.json`, qui bloque les appels dangereux (chargement de modules, `reboot`, `kexec`, certains `mount`…) :

```bash
podman run --rm alpine:3.22 grep -E 'Seccomp|NoNewPrivs' /proc/self/status
```

```
NoNewPrivs:	0
Seccomp:	2
Seccomp_filters:	1
```

`Seccomp: 2` signifie « mode filtre actif ». `--security-opt seccomp=unconfined` le désactive (à éviter), `--security-opt seccomp=profil.json` en applique un autre.

**`no-new-privileges`** empêche un processus de gagner des privilèges par un binaire *setuid* (`sudo`, `su`…) : `--security-opt no-new-privileges` fait passer `NoNewPrivs` à 1.

**Modes de namespace user (`--userns`)** :

| Mode | Effet | Usage |
|---|---|---|
| *(défaut rootless)* | root du conteneur = votre UID ; autres UID = plage subordonnée | Cas général |
| `keep-id` | Votre UID garde la même valeur dans le conteneur | Développement, dossiers partagés |
| `auto` | Podman attribue au conteneur une plage **distincte** de 1024 UID dans vos UID subordonnés | Isoler les conteneurs **entre eux** |
| `nomap` | Votre UID n'est pas mappé du tout dans le conteneur | Le conteneur ne peut rien faire sur vos fichiers |
| *(défaut rootful)* | **Aucun** namespace user : UID du conteneur = UID de l'hôte | Comme Docker |
| `--userns=auto` en rootful | Plage dédiée prise dans `/etc/subuid` de l'utilisateur `containers` | Rootful mais sans vrai root dans le conteneur |

```bash
podman run --rm --userns=auto alpine:3.22 cat /proc/self/uid_map
```

```
         0          1       1024
```

Avec `auto`, le root du conteneur n'est même plus `vagrant` : c'est l'UID 1 du namespace de Podman, soit l'UID **100000** de l'hôte. Deux conteneurs `--userns=auto` reçoivent des plages **différentes** : l'un ne peut pas lire les fichiers de l'autre, même en cas d'évasion.

**Une configuration durcie** pour un service qui n'a besoin d'aucun privilège :

```bash
podman run -d --name dur \
  --cap-drop all \
  --security-opt no-new-privileges \
  --read-only --tmpfs /tmp \
  --userns=auto \
  -p 8081:8080 docker.io/nginxinc/nginx-unprivileged:1.28-alpine
curl -s -o /dev/null -w '%{http_code}\n' 127.0.0.1:8081
podman top dur user huser args
```

```
200
USER        HUSER       COMMAND
nginx       100101      nginx: master process nginx -g daemon off;
nginx       100101      nginx: worker process
nginx       100101      nginx: worker process
```

L'image `nginx-unprivileged` tourne sous l'utilisateur `nginx` et écoute sur 8080 : aucune capability n'est nécessaire. `--read-only` rend la racine non inscriptible ; `--tmpfs /tmp` fournit à nginx le seul dossier où il écrit (fichiers temporaires, PID).

> 📌 **À retenir** : la sécurité d'un conteneur Podman empile plusieurs barrières : **namespace user** (rootless ou `--userns=auto`), **capabilities** réduites, **seccomp**, **no-new-privileges**, **AppArmor/SELinux**, système de fichiers en **lecture seule**. On retrouvera exactement les mêmes leviers dans le `securityContext` de Kubernetes (chapitre 9).

```bash
# Nettoyage
podman rm -f web dur
```

---

## Résumé

- Podman n'a **pas de démon** : `podman run` prépare le conteneur, le confie à **`conmon`** et au runtime (`crun`), puis se termine. Un `conmon` par conteneur, propriété de l'utilisateur.
- Chaque utilisateur a son **magasin** (`~/.local/share/containers/storage`), distinct de celui de root (`/var/lib/containers/storage`). La configuration (`containers.conf`, `storage.conf`, `registries.conf`) est commune à Podman, Buildah et Skopeo.
- Une **API REST** compatible Docker est disponible à la demande (`podman.socket`), sans privilège en rootless.
- Le **rootless** repose sur le **namespace user** : root du conteneur = votre UID ; les autres UID viennent de la plage de `/etc/subuid`, écrite par `newuidmap`.
- Les **dossiers montés** subissent cette traduction : `podman unshare`, `:U` ou `--userns=keep-id` règlent les problèmes de propriété.
- Le réseau rootless passe par **`pasta`**, qui conserve l'adresse du client. Les **ports < 1024** sont refusés sans réglage (`ip_unprivileged_port_start`).
- Les conteneurs sont durcis par les **capabilities** (11 par défaut), **seccomp**, **AppArmor/SELinux** (options `:z`/`:Z`), et peuvent l'être davantage (`--cap-drop all`, `no-new-privileges`, `--read-only`, `--userns=auto`).

---

## Glossaire

| Terme | Définition |
|---|---|
| **AppArmor** | Module de sécurité Linux qui confine des programmes selon des profils (Debian, Ubuntu, SUSE). |
| **`conmon`** | Moniteur de conteneur : petit processus, un par conteneur, qui garde les journaux et le code de sortie. |
| **Fork/exec** | Modèle Unix où un processus crée un enfant (*fork*) qui exécute un autre programme (*exec*). |
| **Graphroot** | Dossier du magasin d'images et de couches de Podman. |
| **Linger** | Option de systemd-logind qui maintient la session d'un utilisateur sans connexion ouverte. |
| **`newuidmap` / `newgidmap`** | Binaires setuid qui écrivent la table de correspondance d'un namespace user, selon `/etc/subuid` et `/etc/subgid`. |
| **No-new-privileges** | Drapeau du noyau qui interdit à un processus et à ses enfants de gagner des privilèges. |
| **`pasta`** | Outil réseau en espace utilisateur (projet *passt*), défaut de Podman 5 en rootless. |
| **`podman unshare`** | Exécute une commande dans le namespace user de Podman. |
| **Rootful** | Podman exécuté par root (`sudo podman`) : pas de namespace user par défaut. |
| **Rootless** | Podman exécuté par un utilisateur ordinaire, grâce au namespace user. |
| **seccomp** | Filtre des appels système autorisés à un processus. |
| **SELinux** | Module de sécurité Linux à base d'étiquettes (RHEL, Fedora). |
| **Socket activation** | systemd écoute sur un socket et ne démarre le service qu'à la première connexion. |
| **`slirp4netns`** | Ancien outil réseau rootless de Podman, remplacé par `pasta`. |
| **UID subordonné** (*subuid*) | UID délégué à un utilisateur pour ses namespaces user (`/etc/subuid`). |
| **`--userns=keep-id`** | Mode où votre UID garde sa valeur dans le conteneur. |

---

## Travaux pratiques

> Prérequis : laboratoire démarré, connexion sur **`cp1`** en tant que `vagrant`, **sans `sudo`** sauf mention contraire. Images pré-téléchargées : `alpine:3.22`, `nginx:1.28-alpine`. Pour les questions « réseau », `node1` sert de client.
>
> Solutions : [Exercices/02_PodmanArchitectureRootless.md](Exercices/02_PodmanArchitectureRootless.md)

### TP 1 — Sans démon

1. Lancez un nginx `tp1` publié sur le port 8080. Affichez l'arbre des processus de `vagrant` (`ps -o pid,ppid,user,comm --forest -u vagrant`). Quel est le parent de nginx ? Quel est le parent de ce parent ?
2. Y a-t-il un démon Podman ? Vérifiez avec `pgrep`, puis avec `systemctl --user status podman.socket`.
3. Tuez le processus `conmon` de `tp1` (`kill`). Le conteneur s'arrête-t-il ? Que montre `podman ps -a` ? Qu'en déduisez-vous sur le rôle de `conmon` ?

### TP 2 — Magasins et configuration

1. Avec `podman info`, relevez le dossier des images, le dossier d'exécution et le pilote de stockage, en rootless puis en rootful (`sudo podman info`).
2. Comptez les images de chaque magasin. Pourquoi l'image `registry:3` n'apparaît-elle que d'un côté ?
3. Copiez l'image `alpine:3.22` du magasin de `vagrant` vers celui de root, sans registre.
4. Dans quels dossiers Podman cherche-t-il `containers.conf` ? Créez `~/.config/containers/containers.conf` pour que **vos** conteneurs aient par défaut le fuseau horaire `Europe/Brussels` (`[containers]` → `tz = "Europe/Brussels"`). Vérifiez avec `podman run --rm alpine:3.22 date`, puis avec `sudo podman`. Supprimez le fichier.

### TP 3 — User namespaces

1. Affichez votre plage d'UID subordonnés et la table `uid_map` de Podman. À quel UID de l'hôte correspond l'UID 70 (`postgres`) d'un conteneur ?
2. Lancez un `postgres:17-alpine` (`-e POSTGRES_PASSWORD=x`), attendez quelques secondes, puis vérifiez votre calcul avec `podman top … user huser` et `ps` sur l'hôte.
3. Lancez `alpine:3.22 id` avec `--userns=keep-id`, puis avec `--userns=auto`. Affichez chaque fois la table `uid_map`. À quel UID de l'hôte correspond root dans chaque cas ?
4. Pourquoi `newuidmap` est-il *setuid root* ? Que se passerait-il si un utilisateur pouvait écrire librement sa table `uid_map` ?

### TP 4 — Fichiers et volumes

1. Créez `~/tp4/site/index.html` et servez-le avec nginx (`-v ~/tp4/site:/usr/share/nginx/html:ro`, port 8082). Vérifiez avec `curl`.
2. Avec un conteneur `alpine:3.22` jetable qui monte `~/tp4/partage` sur `/p` : créez `/p/a.txt` en root, puis `/p/b.txt` avec `--user 1000:1000`. Que se passe-t-il ? Recommencez en ajoutant l'option `:U` au montage. Affichez les propriétaires avec `ls -ln` sur l'hôte et avec `podman unshare ls -ln`. Expliquez.
3. Supprimez `~/tp4` depuis l'hôte. Pourquoi est-ce refusé ? Supprimez-le.
4. Comparez avec un **volume nommé** : où sont ses fichiers, et à qui appartiennent-ils sur l'hôte ?

### TP 5 — Réseau rootless

1. Quel outil réseau Podman utilise-t-il ? Quelles adresses voit un conteneur ? Comparez avec celles de l'hôte.
2. Publiez nginx sur le port 8083 et interrogez-le depuis `node1`. Quelle adresse client apparaît dans les journaux ? Recommencez avec `--network slirp4netns`. Différence ?
3. Essayez de publier nginx sur le port 443. Que se passe-t-il ? Dans quel état est le conteneur ?
4. Abaissez temporairement le seuil des ports non privilégiés à 900 (`sudo sysctl -w`), publiez sur le port 900, testez, puis remettez 1024. Pourquoi ce réglage est-il à manier avec prudence ?

### TP 6 — Durcissement

1. Comparez les capabilities effectives d'un conteneur Podman rootless et d'un conteneur Podman rootful (`capsh --decode`). Combien en ont-ils ? Que valent-elles réellement en rootless ?
2. Vérifiez qu'un conteneur rootless ne peut pas changer son nom d'hôte (`hostname x`) ni créer de périphérique (`mknod`). Lequel de ces deux refus vient des capabilities, lequel du rootless ?
3. Affichez le profil AppArmor d'un conteneur rootful et d'un conteneur rootless. Expliquez la différence.
4. Lancez `nginxinc/nginx-unprivileged:1.28-alpine` avec `--cap-drop all --read-only --security-opt no-new-privileges`. Fonctionne-t-il ? Que faut-il ajouter pour un nginx classique (`nginx:1.28-alpine`) ?

### Exercice d'application

> **[Carnet](exercices/02_PodmanRootless/carnet/README.md)** : déployer en rootless un service Python livré par une équipe de développement (utilisateur imposé, données persistantes, port 800, accès depuis le réseau). Corrigé : [exercices/solutions/02_PodmanRootless/carnet/](exercices/solutions/02_PodmanRootless/carnet/README.md).

---

➡️ **Chapitre suivant** : [3. Podman au quotidien](03_PodmanAuQuotidien.md)
