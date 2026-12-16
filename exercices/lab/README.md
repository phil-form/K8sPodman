# Laboratoire des exercices — Kubernetes & Podman

Trois machines virtuelles **Debian 13** reliées par un réseau privé, pour faire les exercices d'application sur votre propre ordinateur. `vagrant up` y installe l'**environnement du cours** : Podman et ses outils, le registre d'images `cp1:5000` (avec l'image du backend), NFS, Helm et Kompose. **Kubernetes n'est pas installé** : c'est vous qui créez le cluster (étape C), au chapitre 5.

```
                 réseau privé VirtualBox (host-only) 192.168.56.0/24
  ┌──────────────────────┐ ┌──────────────────────┐ ┌──────────────────────┐
  │ cp1     .121   3 Go  │ │ node1   .122   2 Go  │ │ node2   .123   2 Go  │
  │ installé :           │ │ installé :           │ │ installé :           │
  │  Podman              │ │  Podman              │ │  Podman              │
  │  registre cp1:5000   │ │                      │ │                      │
  │  serveur NFS         │ │  client NFS          │ │  client NFS          │
  │  Helm, Kompose       │ │                      │ │                      │
  │ à installer :        │ │ à installer :        │ │ à installer :        │
  │  k3s server          │ │  k3s agent           │ │  k3s agent           │
  └──────────────────────┘ └──────────────────────┘ └──────────────────────┘
      eth0 : NAT VirtualBox (Internet), 10.0.2.15 sur les trois VM
      eth1 : réseau privé, adresses 192.168.56.121 à .123
```

| Élément | Détail |
|---|---|
| Système | `bento/debian-13`, 2 vCPU par VM |
| Mémoire | 7 Go au total (3 + 2 + 2) ; réglable, voir plus bas |
| Utilisateur | `vagrant`, `sudo` sans mot de passe |
| Noms | `cp1`, `node1`, `node2` résolus entre les VM (`/etc/hosts`) |
| Énoncés | Copiés dans `~/exercices` sur chaque VM ; sources du backend de la boutique dans `~/exercices/backend` |

---

## 1. Prérequis sur votre ordinateur

- **VirtualBox 7** : <https://www.virtualbox.org/wiki/Downloads>
- **Vagrant 2.4** : <https://developer.hashicorp.com/vagrant/install>
- La **virtualisation** activée dans le BIOS/UEFI (Intel VT-x ou AMD-V).
- **8 Go** de mémoire libres (16 Go de mémoire au total conseillés) et 15 Go d'espace disque.

> ⚠️ **Windows** : si Hyper-V, WSL 2 ou Docker Desktop sont actifs, VirtualBox fonctionne mais beaucoup plus lentement (une tortue verte s'affiche dans la barre d'état de la VM). Pour la durée des exercices, vous pouvez désactiver la fonctionnalité Windows « Plateforme de l'hyperviseur Windows » (`Activer ou désactiver des fonctionnalités Windows`), puis redémarrer.

> 💡 **macOS** : VirtualBox ne fonctionne que sur les Mac à processeur **Intel**. Sur un Mac Apple Silicon (M1 à M4), demandez une alternative au formateur.

---

## 2. Démarrer les VM

Dans **PowerShell** (Windows) ou un terminal (Linux, macOS), depuis **ce** dossier :

```powershell
vagrant up              # crée et installe les 3 VM ; ~15 min la première fois (box, paquets, image backend)
vagrant status          # cp1, node1, node2 : running
vagrant ssh cp1         # se connecter à cp1 (exit pour sortir)
```

Pour la partie **Podman** (exercices des chapitres 2 à 4), `cp1` suffit : `vagrant up cp1`.

| Besoin | Commande (depuis ce dossier) |
|---|---|
| Se connecter | `vagrant ssh cp1` (ou `node1`, `node2`) |
| Éteindre / rallumer | `vagrant halt` / `vagrant up` |
| Recopier les énoncés (nouveaux exercices) | `vagrant provision` (votre `~/exercices` existant n'est **pas** écrasé : renommez-le d'abord pour obtenir une copie neuve). L'installation est relancée aussi, sans rien casser : ce qui est en place est conservé |
| Tout effacer et recommencer | `vagrant destroy -f` puis `vagrant up` |

**Moins de mémoire.** Sur un ordinateur à 8 Go, donnez 1,5 Go à chaque VM :

```powershell
$env:LABO_MEMOIRE=1536 ; vagrant up        # PowerShell
LABO_MEMOIRE=1536 vagrant up               # Linux, macOS
```

**Depuis votre navigateur**, les VM sont joignables à leur adresse : `http://192.168.56.121:8080/`, par exemple.

---

## 3. L'environnement, au fil de la formation

| Étape | Chapitre | État après `vagrant up` |
|---|---|---|
| A — Podman | 2 | ✅ installé sur les trois VM |
| B — Registres et registre `cp1:5000` (image `backend:1.0`) | 3 | ✅ installé |
| C — Kubernetes (k3s) | 5 | ⬜ **à faire** : vous créez le cluster |
| D — NFS | 3 et 7 | ✅ installé |
| E — Helm, Kompose / opérateur CloudNativePG | 11 | ✅ Helm et Kompose / ⬜ **à faire** : l'opérateur (il lui faut le cluster) |

Pour les étapes déjà faites, **vérifiez** simplement l'état de vos VM (commande « Vérifier » de chaque étape). Les commandes exécutées par `vagrant up` restent détaillées dans les blocs repliés : elles sont expliquées dans le chapitre correspondant, et vous permettent de refaire l'installation sur une autre machine.

### Étape A — Podman (chapitre 2), sur les **trois** VM : ✅ déjà fait

`vagrant up` a installé Podman, Buildah, Skopeo, `podman-compose`, le réseau rootless `passt` et quelques outils (`curl`, `jq`, `git`), donné à `vagrant` des plages d'UID et de GID subordonnés (`/etc/subuid`, `/etc/subgid`), et activé son *linger* (ses services tournent sans session ouverte : chapitre 4).

Vérifier (sur chaque VM) :

```bash
podman --version
podman info --format '{{.Host.Security.Rootless}}'
podman run --rm docker.io/library/alpine:3.22 echo ok
```

```
podman version 5.4.2
true
ok
```

<details>
<summary>Commandes exécutées par <code>vagrant up</code></summary>

```bash
sudo apt-get update
sudo apt-get install -y podman podman-compose buildah skopeo passt uidmap crun curl jq tree git bash-completion
grep vagrant /etc/subuid /etc/subgid || sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 vagrant
sudo loginctl enable-linger vagrant
```

</details>

### Étape B — Registres et registre du labo (chapitre 3) : ✅ déjà fait

`vagrant up` a :

1. configuré Podman sur les **trois** VM (`/etc/containers/registries.conf.d/50-formation.conf`) pour :
   - résoudre les noms courts (`nginx`) sur `docker.io` ;
   - passer par le **miroir** `mirror.gcr.io` pour Docker Hub (Docker Hub limite le nombre de téléchargements par adresse IP : erreur `429 Too Many Requests`) ;
   - accepter le registre `cp1:5000` en **HTTP** (`insecure`) ;
2. lancé sur **`cp1`** un **registre d'images** (`docker.io/library/registry:3`) en **rootful**, sur le port 5000, avec un volume pour ses données, relancé au démarrage de la VM (au chapitre 4, vous pourrez le transformer en Quadlet) ;
3. construit l'image du **backend** de la boutique à partir de `~/exercices/backend` (son `Dockerfile` est fourni) et l'a publiée sous **`cp1:5000/backend:1.0`** : les exercices la considèrent comme « déjà construite par l'équipe de développement ».

Vérifier (depuis `node1`) :

```bash
curl -s http://cp1:5000/v2/_catalog
curl -s http://cp1:5000/v2/backend/tags/list
```

```
{"repositories":["backend"]}
{"name":"backend","tags":["1.0"]}
```

<details>
<summary>Commandes exécutées par <code>vagrant up</code></summary>

Sur les trois VM :

```bash
sudo tee /etc/containers/registries.conf.d/50-formation.conf <<'EOF'
unqualified-search-registries = ["docker.io"]

[[registry]]
prefix   = "docker.io"
location = "docker.io"
[[registry.mirror]]
location = "mirror.gcr.io"

[[registry]]
location = "cp1:5000"
insecure = true
EOF
```

Sur `cp1` :

```bash
sudo podman run -d --name registry -p 5000:5000 --restart=always \
  -v registry-data:/var/lib/registry docker.io/library/registry:3
sudo systemctl enable podman-restart.service      # relance les conteneurs --restart=always au démarrage

cd ~/exercices/backend
podman build --format docker -t cp1:5000/backend:1.0 .
podman push cp1:5000/backend:1.0
```

</details>

### Étape C — Kubernetes avec k3s (avant l'exercice du chapitre 5) : ⬜ à faire

> 💡 Toutes les commandes, dans l'ordre, sur une seule page : [mise-en-place-k8s.md](mise-en-place-k8s.md).

1. Sur les **trois** VM, **avant** d'installer k3s, déclarez à containerd le miroir de Docker Hub et le registre `cp1:5000` en HTTP : fichier `/etc/rancher/k3s/registries.yaml`.
2. Sur **`cp1`**, installez k3s en mode **server**, avec un jeton de votre choix.
3. Sur **`node1`** et **`node2`**, installez k3s en mode **agent**, qui rejoint `https://192.168.56.121:6443` avec le même jeton.
4. Rendez `kubectl` utilisable par `vagrant` sur `cp1` (fichier `~/.kube/config`), puis sur `node1` et `node2`.
5. Vérifiez : `kubectl get nodes -o wide` affiche **3 nœuds `Ready`**, avec leurs adresses en `192.168.56.x`.

> ⚠️ **Le piège de VirtualBox.** Chaque VM a **deux** cartes réseau : `eth0` (NAT, pour Internet) porte la **même** adresse `10.0.2.15` sur les trois VM, et `eth1` porte l'adresse du réseau privé. Sans précaution, k3s choisit `eth0` : les nœuds s'annoncent tous en `10.0.2.15` et les pods d'un nœud ne joignent pas ceux des autres. Indiquez à k3s l'adresse du nœud (`--node-ip`) et l'interface du réseau des pods (`--flannel-iface eth1`).

<details>
<summary>Solution</summary>

Sur les trois VM :

```bash
sudo mkdir -p /etc/rancher/k3s
sudo tee /etc/rancher/k3s/registries.yaml <<'EOF'
mirrors:
  docker.io:
    endpoint:
      - "https://mirror.gcr.io"
  "cp1:5000":
    endpoint:
      - "http://cp1:5000"
EOF
```

Sur `cp1` :

```bash
curl -sfL https://get.k3s.io | K3S_TOKEN=mon-jeton-du-labo sh -s - server \
  --node-ip 192.168.56.121 --advertise-address 192.168.56.121 --flannel-iface eth1 \
  --tls-san cp1 --write-kubeconfig-mode 644
mkdir -p ~/.kube && cp /etc/rancher/k3s/k3s.yaml ~/.kube/config && chmod 600 ~/.kube/config
kubectl get nodes
```

Sur `node1` (et `node2` avec `192.168.56.123`) :

```bash
curl -sfL https://get.k3s.io | K3S_URL=https://192.168.56.121:6443 K3S_TOKEN=mon-jeton-du-labo \
  sh -s - agent --node-ip 192.168.56.122 --flannel-iface eth1
```

`kubectl` sur `node1` et `node2` : récupérer le kubeconfig de `cp1` en remplaçant `127.0.0.1` par l'adresse de `cp1` :

```bash
sudo ln -sf /usr/local/bin/k3s /usr/local/bin/kubectl
mkdir -p ~/.kube
ssh cp1 cat /etc/rancher/k3s/k3s.yaml | sed 's/127.0.0.1/192.168.56.121/' > ~/.kube/config   # mot de passe : vagrant
chmod 600 ~/.kube/config
kubectl get nodes -o wide
```

Confort (sur chaque VM) : complétion et alias `k`.

```bash
echo 'source <(kubectl completion bash); alias k=kubectl; complete -o default -F __start_kubectl k' >> ~/.bashrc
```

</details>

> 💡 Les **ports 80 et 443** de chaque nœud sont ensuite occupés par **Traefik**, le contrôleur d'Ingress installé par k3s (chapitre 8). Pour vos conteneurs Podman, publiez sur des ports à partir de **8080**.


### Étape D — Un partage NFS (chapitre 3 pour Podman, chapitre 7 pour Kubernetes) : ✅ déjà fait

`cp1` est **serveur NFS** ; les trois VM en sont **clientes** (Podman comme Kubernetes appellent la commande `mount.nfs` du système). `vagrant up` a installé le serveur (`nfs-kernel-server`) sur `cp1`, créé le dossier `/srv/nfs` avec deux sous-dossiers `podman` et `k8s` accessibles en écriture à tous (`0777`), exporté `/srv/nfs` en lecture-écriture au réseau `192.168.56.0/24` (fichier `/etc/exports.d/formation.exports`), et installé le client (`nfs-common`) sur les trois VM.

Vérifier depuis `node1` : montez le partage dans `/mnt`, écrivez un fichier **avec `sudo`**, regardez son propriétaire, puis démontez.

```bash
sudo mount -t nfs cp1:/srv/nfs/podman /mnt
sudo sh -c 'echo essai > /mnt/essai.txt'
ls -ln /mnt
sudo rm /mnt/essai.txt
sudo umount /mnt
```

```
total 4
-rw-r--r-- 1 65534 65534 6 Dec 16 10:10 essai.txt
```

> 💡 Le fichier écrit par root appartient à `65534` (`nobody`) : c'est le **`root_squash`** du serveur, actif par défaut. Gardez-le : c'est une protection (le root d'un client n'est pas root sur le serveur), d'où les droits `0777` sur les dossiers partagés.

<details>
<summary>Commandes exécutées par <code>vagrant up</code></summary>

Sur `cp1` :

```bash
sudo apt-get install -y nfs-kernel-server
sudo install -d -m 0777 /srv/nfs/podman /srv/nfs/k8s
echo "/srv/nfs  192.168.56.0/24(rw,sync,no_subtree_check)" | sudo tee /etc/exports.d/formation.exports
sudo exportfs -ra
sudo exportfs -s
```

```
/srv/nfs  192.168.56.0/24(sync,wdelay,hide,no_subtree_check,sec=sys,rw,secure,root_squash,no_all_squash)
```

Sur les trois VM :

```bash
sudo apt-get install -y nfs-common
```

</details>

### Étape E — Helm, Kompose et l'opérateur CloudNativePG (avant l'exercice du chapitre 11) : en partie à faire

Kustomize est intégré à `kubectl` (`kubectl apply -k`) : rien à installer. Helm et Kompose sont des binaires posés dans `/usr/local/bin` de **`cp1`**.

1. ✅ **Helm 4** (archive `helm-v4.3.3-linux-amd64.tar.gz` sur `get.helm.sh`) et **Kompose** (`kompose-linux-amd64`, version `v1.39.0`, dans les *releases* GitHub du projet `kubernetes/kompose`) sont **déjà installés** par `vagrant up`. Vérifiez avec `helm version --short` et `kompose version`.
2. ⬜ Une fois le cluster créé, installez l'opérateur **CloudNativePG 1.31** à partir de son manifeste publié (`releases/cnpg-1.31.0.yaml` de la branche `release-1.31` du dépôt `cloudnative-pg/cloudnative-pg`). Attention : il s'applique en `--server-side` (certaines de ses CRD sont trop grosses pour un `apply` classique).
3. Vérifiez : le Deployment `cnpg-controller-manager` du namespace `cnpg-system` est prêt, et `kubectl get crd | grep -c cnpg.io` affiche `11`.

<details>
<summary>Solution</summary>

Helm et Kompose, sur `cp1` (déjà exécuté par `vagrant up`) :

```bash
curl -fsSL https://get.helm.sh/helm-v4.3.3-linux-amd64.tar.gz | tar xz -C /tmp linux-amd64/helm
sudo install -m 755 /tmp/linux-amd64/helm /usr/local/bin/helm && rm -rf /tmp/linux-amd64
sudo curl -fsSL -o /usr/local/bin/kompose https://github.com/kubernetes/kompose/releases/download/v1.39.0/kompose-linux-amd64
sudo chmod 755 /usr/local/bin/kompose
helm version --short
kompose version
```

```
v4.3.3+gcd79a89
1.39.0 (f90c0f540)
```

L'opérateur, sur `cp1`, une fois le cluster créé (étape C) :

```bash
kubectl apply --server-side -f https://raw.githubusercontent.com/cloudnative-pg/cloudnative-pg/release-1.31/releases/cnpg-1.31.0.yaml
kubectl -n cnpg-system rollout status deploy/cnpg-controller-manager
kubectl get crd | grep -c cnpg.io
```

```
deployment "cnpg-controller-manager" successfully rolled out
11
```

Pour le désinstaller à la fin de l'exercice : `kubectl delete -f` avec la même adresse.

</details>
---

## 4. Remise en ordre entre deux exercices

| Quoi | Commande |
|---|---|
| Conteneurs, pods et volumes Podman (rootless) | `podman pod rm -af ; podman rm -af ; podman volume prune -f` |
| Un namespace Kubernetes et tout son contenu | `kubectl delete namespace <nom>` |
| Une VM complètement | `vagrant destroy -f node2 ; vagrant up node2` (Podman, registre, NFS, Helm et Kompose sont réinstallés ; k3s : refaire l'étape C pour cette VM) |

> 💡 Travaillez dans un **namespace par exercice** (`kubectl create namespace boutique`) : le supprimer efface tout l'exercice d'un coup.
