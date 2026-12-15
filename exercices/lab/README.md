# Laboratoire des exercices — Kubernetes & Podman

Trois machines virtuelles **Debian 13** reliées par un réseau privé, pour faire les exercices d'application sur votre propre ordinateur. Les VM sont **nues** : c'est à vous d'y installer Podman, le registre d'images et Kubernetes, au fil de la formation.

```
                 réseau privé VirtualBox (host-only) 192.168.56.0/24
  ┌──────────────────────┐ ┌──────────────────────┐ ┌──────────────────────┐
  │ cp1     .121   3 Go  │ │ node1   .122   2 Go  │ │ node2   .123   2 Go  │
  │ à installer :        │ │ à installer :        │ │ à installer :        │
  │  Podman              │ │  Podman              │ │  Podman              │
  │  registre cp1:5000   │ │                      │ │                      │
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
vagrant up              # crée les 3 VM ; ~5 min la première fois (téléchargement de la box)
vagrant status          # cp1, node1, node2 : running
vagrant ssh cp1         # se connecter à cp1 (exit pour sortir)
```

Pour la partie **Podman** (exercices des chapitres 2 à 4), `cp1` suffit : `vagrant up cp1`.

| Besoin | Commande (depuis ce dossier) |
|---|---|
| Se connecter | `vagrant ssh cp1` (ou `node1`, `node2`) |
| Éteindre / rallumer | `vagrant halt` / `vagrant up` |
| Recopier les énoncés (nouveaux exercices) | `vagrant provision` (votre `~/exercices` existant n'est **pas** écrasé : renommez-le d'abord pour obtenir une copie neuve) |
| Tout effacer et recommencer | `vagrant destroy -f` puis `vagrant up` |

**Moins de mémoire.** Sur un ordinateur à 8 Go, donnez 1,5 Go à chaque VM :

```powershell
$env:LABO_MEMOIRE=1536 ; vagrant up        # PowerShell
LABO_MEMOIRE=1536 vagrant up               # Linux, macOS
```

**Depuis votre navigateur**, les VM sont joignables à leur adresse : `http://192.168.56.121:8080/`, par exemple.

---

## 3. Installer l'environnement, au fil de la formation

Chaque étape correspond à un chapitre du cours, qui explique les commandes. Faites-la **avant** les exercices du chapitre. Les commandes complètes sont dans les blocs repliés « Solution » : essayez d'abord avec le cours.

### Étape A — Podman (avant l'exercice du chapitre 2), sur les **trois** VM

1. Installez Podman, Buildah, Skopeo, `podman-compose`, le réseau rootless `passt`, et quelques outils (`curl`, `jq`).
2. Vérifiez que `vagrant` dispose de plages d'UID et de GID subordonnés (`/etc/subuid`, `/etc/subgid`).
3. Activez le *linger* pour `vagrant` (ses services doivent tourner sans session ouverte : chapitre 4).
4. Vérifiez : `podman info --format '{{.Host.Security.Rootless}}'` doit afficher `true`, et `podman run --rm docker.io/library/alpine:3.22 echo ok` doit fonctionner.

<details>
<summary>Solution</summary>

```bash
sudo apt-get update
sudo apt-get install -y podman podman-compose buildah skopeo passt uidmap crun curl jq tree
grep vagrant /etc/subuid /etc/subgid || sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 vagrant
sudo loginctl enable-linger vagrant
podman info --format '{{.Host.Security.Rootless}}'
podman run --rm docker.io/library/alpine:3.22 echo ok
```

</details>

### Étape B — Registres et registre du labo (avant l'exercice du chapitre 3)

1. Sur les **trois** VM, configurez Podman (`/etc/containers/registries.conf.d/50-formation.conf`) pour :
   - résoudre les noms courts (`nginx`) sur `docker.io` ;
   - passer par le **miroir** `mirror.gcr.io` pour Docker Hub (Docker Hub limite le nombre de téléchargements par adresse IP : erreur `429 Too Many Requests`) ;
   - accepter le registre `cp1:5000` en **HTTP** (`insecure`).
2. Sur **`cp1`**, lancez un **registre d'images** (`docker.io/library/registry:3`) en **rootful** (`sudo podman`), sur le port 5000, avec un volume pour ses données, et faites-le redémarrer avec la VM (au chapitre 4, vous pourrez le transformer en Quadlet).
3. Depuis `node1`, vérifiez qu'il répond : `curl http://cp1:5000/v2/_catalog`.
4. Sur `cp1`, construisez l'image du **backend** de la boutique à partir de `~/exercices/backend` (son `Dockerfile` est fourni) et publiez-la sous **`cp1:5000/backend:1.0`** : les exercices la considèrent comme « déjà construite par l'équipe de développement ».

<details>
<summary>Solution</summary>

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
curl -s http://cp1:5000/v2/_catalog

cd ~/exercices/backend
podman build --format docker -t cp1:5000/backend:1.0 .
podman push cp1:5000/backend:1.0
curl -s http://cp1:5000/v2/_catalog                # {"repositories":["backend"]}
```

</details>

### Étape C — Kubernetes avec k3s (avant l'exercice du chapitre 5)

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

---

## 4. Remise en ordre entre deux exercices

| Quoi | Commande |
|---|---|
| Conteneurs, pods et volumes Podman (rootless) | `podman pod rm -af ; podman rm -af ; podman volume prune -f` |
| Un namespace Kubernetes et tout son contenu | `kubectl delete namespace <nom>` |
| Une VM complètement | `vagrant destroy -f node2 ; vagrant up node2` (puis refaire ses étapes d'installation) |

> 💡 Travaillez dans un **namespace par exercice** (`kubectl create namespace boutique`) : le supprimer efface tout l'exercice d'un coup.
