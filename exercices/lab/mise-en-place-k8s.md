# Mise en place de Kubernetes (k3s) sur le labo

Le cluster n'est **pas** créé par `vagrant up` : c'est l'étape C du [guide du labo](README.md), à faire avant l'exercice du chapitre 5. Podman, le registre `cp1:5000` et NFS sont déjà installés.

```
  cp1   192.168.56.121   k3s server (plan de contrôle)
  node1 192.168.56.122   k3s agent
  node2 192.168.56.123   k3s agent
```

---

## 1. Sur les trois VM : déclarer les registres à containerd (avant d'installer k3s)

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

## 2. Sur `cp1` : le serveur

```bash
curl -sfL https://get.k3s.io | K3S_TOKEN=mon-jeton-du-labo sh -s - server \
  --node-ip 192.168.56.121 --advertise-address 192.168.56.121 --flannel-iface eth1 \
  --tls-san cp1 --write-kubeconfig-mode 644
mkdir -p ~/.kube && cp /etc/rancher/k3s/k3s.yaml ~/.kube/config && chmod 600 ~/.kube/config
kubectl get nodes
```

## 3. Sur `node1` et `node2` : les agents

Sur `node1` :

```bash
curl -sfL https://get.k3s.io | K3S_URL=https://192.168.56.121:6443 K3S_TOKEN=mon-jeton-du-labo \
  sh -s - agent --node-ip 192.168.56.122 --flannel-iface eth1
```

Sur `node2` :

```bash
curl -sfL https://get.k3s.io | K3S_URL=https://192.168.56.121:6443 K3S_TOKEN=mon-jeton-du-labo \
  sh -s - agent --node-ip 192.168.56.123 --flannel-iface eth1
```

> ⚠️ `--node-ip` et `--flannel-iface eth1` sont indispensables : sans eux, k3s choisit `eth0` (NAT VirtualBox), qui porte la **même** adresse `10.0.2.15` sur les trois VM, et les pods d'un nœud ne joignent pas ceux des autres.

## 4. Vérifier (sur `cp1`)

```bash
kubectl wait --for=condition=Ready node --all --timeout=180s
kubectl get nodes -o wide
```

```
NAME    STATUS   ROLES           AGE   VERSION        INTERNAL-IP      ...
cp1     Ready    control-plane   50s   v1.37.3+k3s1   192.168.56.121   ...
node1   Ready    <none>          4s    v1.37.3+k3s1   192.168.56.122   ...
```

(Sortie relevée avec `cp1` et `node1` ; `node2` s'ajoute de la même façon, en `192.168.56.123`.) Les trois nœuds doivent être `Ready`, avec leur adresse en `192.168.56.x`.

Test rapide : un pod tiré du registre du labo.

```bash
kubectl create deployment essai --image=cp1:5000/backend:1.0
kubectl rollout status deployment/essai
kubectl get pods -o wide
kubectl delete deployment essai
```

## 5. `kubectl` sur `node1` et `node2` (facultatif)

On récupère le kubeconfig de `cp1`, en remplaçant `127.0.0.1` par l'adresse de `cp1` :

```bash
sudo ln -sf /usr/local/bin/k3s /usr/local/bin/kubectl
mkdir -p ~/.kube
ssh cp1 cat /etc/rancher/k3s/k3s.yaml | sed 's/127.0.0.1/192.168.56.121/' > ~/.kube/config   # mot de passe : vagrant
chmod 600 ~/.kube/config
kubectl get nodes
```

> 💡 Si `ssh cp1` refuse le mot de passe : sur `cp1`, affichez le fichier (`cat ~/.kube/config`), puis collez son contenu dans `~/.kube/config` du nœud en remplaçant `127.0.0.1` par `192.168.56.121`.

## 6. Confort (sur chaque VM)

```bash
echo 'source <(kubectl completion bash); alias k=kubectl; complete -o default -F __start_kubectl k' >> ~/.bashrc
```

---

## Ensuite

- Les ports **80 et 443** des nœuds sont pris par **Traefik** (contrôleur d'Ingress de k3s, chapitre 8) : publiez vos conteneurs Podman à partir du port **8080**.
- Chapitre 11 : l'opérateur CloudNativePG s'installe sur ce cluster (étape E du [guide](README.md)).
- Tout recommencer sur un nœud : `sudo /usr/local/bin/k3s-agent-uninstall.sh` (agents) ou `sudo /usr/local/bin/k3s-uninstall.sh` (`cp1`), puis reprendre ces étapes.
