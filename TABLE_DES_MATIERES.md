# Formation Kubernetes & Podman — Table des matières

- [Partie 1 — Podman](#partie-1--podman)
- [Partie 2 — Kubernetes](#partie-2--kubernetes)
- [Projet fil rouge](#projet-fil-rouge)

> Planning sur 2 jours : [PLANNING.md](PLANNING.md). Laboratoire : [lab/README.md](lab/README.md).

---

## Partie 1 — Podman

### 1. Rappels : conteneurs et standards OCI
- **1.1. Un conteneur est un processus**
  - 1.1.1. Isolation : les namespaces
  - 1.1.2. Limitation : les cgroups v2
  - 1.1.3. Observer un conteneur depuis l'hôte
- **1.2. Les standards OCI**
  - 1.2.1. L'Open Container Initiative et ses trois spécifications
  - 1.2.2. Anatomie d'une image : index, manifeste, configuration, couches
  - 1.2.3. Le bundle OCI et les runtimes bas niveau (`runc`, `crun`)
- **1.3. Des moteurs aux orchestrateurs**
  - 1.3.1. La pile d'exécution : outil, moteur, runtime
  - 1.3.2. Docker, Podman, containerd, CRI-O
  - 1.3.3. La CRI : comment Kubernetes lance des conteneurs
  - 1.3.4. Une image, plusieurs moteurs

### 2. Podman : architecture et rootless
- **2.1. Architecture sans démon**
  - 2.1.1. Le modèle fork/exec et `conmon`
  - 2.1.2. Stockage des images et des conteneurs (rootful, rootless)
  - 2.1.3. L'API REST optionnelle (`podman system service`)
- **2.2. Le mode rootless**
  - 2.2.1. Les *user namespaces* et `/etc/subuid`, `/etc/subgid`
  - 2.2.2. `podman unshare` et propriété des fichiers
  - 2.2.3. Réseau rootless (`pasta`) et ports privilégiés
  - 2.2.4. Limites du rootless
- **2.3. Sécurité**
  - 2.3.1. SELinux, AppArmor et les options de volume `:z` / `:Z`
  - 2.3.2. Capabilities, seccomp et `--userns`

### 3. Podman au quotidien
- **3.1. Une CLI compatible Docker**
  - 3.1.1. Correspondance des commandes, `podman-docker`
  - 3.1.2. Registres, noms courts et `registries.conf`
- **3.2. Images**
  - 3.2.1. Construire avec `podman build` (Containerfile)
  - 3.2.2. Buildah : construire sans Containerfile
  - 3.2.3. Skopeo : inspecter, copier, synchroniser des images
- **3.3. Volumes, réseaux et secrets**
  - 3.3.1. Volumes et *bind mounts*
  - 3.3.2. Réseaux Podman (netavark, DNS)
  - 3.3.3. Secrets (`podman secret`)
- **3.4. Applications multi-conteneurs**
  - 3.4.1. Santé, redémarrage et dépendances
  - 3.4.2. `podman compose`
  - 3.4.3. Podman Desktop et `podman machine` (Windows, macOS)

### 4. Pods et intégration systemd
- **4.1. Les pods Podman**
  - 4.1.1. Pod et conteneur *infra*
  - 4.1.2. Partage du réseau et des namespaces
- **4.2. Le pont vers Kubernetes**
  - 4.2.1. `podman kube generate`
  - 4.2.2. `podman kube play` et `podman kube down`
- **4.3. Quadlet**
  - 4.3.1. Unités `.container`, `.volume`, `.network`, `.pod`, `.kube`
  - 4.3.2. Services rootless et *linger*
  - 4.3.3. Mises à jour automatiques (`podman auto-update`)
- **4.4. Docker ou Podman ?**
  - 4.4.1. Différences de comportement à connaître
  - 4.4.2. Critères de choix

---

## Partie 2 — Kubernetes

### 5. Architecture Kubernetes
- **5.1. Pourquoi un orchestrateur ?**
  - 5.1.1. Du conteneur au cluster
  - 5.1.2. Déclaratif et boucle de réconciliation
- **5.2. Composants**
  - 5.2.1. Plan de contrôle : API server, etcd, scheduler, controller manager
  - 5.2.2. Nœuds : kubelet, kube-proxy, runtime de conteneurs
  - 5.2.3. Modules complémentaires : DNS, CNI, Ingress, métriques
- **5.3. Distributions et installation**
  - 5.3.1. Distributions : k3s, kind, minikube, kubeadm, services managés
  - 5.3.2. Un cluster k3s à trois nœuds
- **5.4. `kubectl`**
  - 5.4.1. kubeconfig, contextes et namespaces
  - 5.4.2. Explorer l'API : `api-resources`, `explain`
  - 5.4.3. Outillage : complétion, alias, formats de sortie (`jsonpath`, `custom-columns`), `--dry-run=client -o yaml`, **k9s**

### 6. Objets fondamentaux
- **6.1. Pods**
  - 6.1.1. Le pod, plus petite unité déployable
  - 6.1.2. Manifestes YAML : `apiVersion`, `kind`, `metadata`, `spec`
  - 6.1.3. Cycle de vie et redémarrage
- **6.2. Deployments et ReplicaSets**
  - 6.2.1. Réplicas et auto-réparation
  - 6.2.2. Mise à l'échelle
- **6.3. Services**
  - 6.3.1. ClusterIP et DNS interne
  - 6.3.2. NodePort et LoadBalancer (ServiceLB)
  - 6.3.3. Endpoints et EndpointSlices
- **6.4. Organisation**
  - 6.4.1. Namespaces
  - 6.4.2. Labels, sélecteurs et annotations
- **6.5. Les nœuds**
  - 6.5.1. Placement des pods
  - 6.5.2. `cordon`, `drain`, `uncordon` : maintenance d'un nœud
  - 6.5.3. Perte d'un nœud : `NotReady`, *taints* et évacuation

### 7. Configuration et stockage
- **7.1. Configuration**
  - 7.1.1. ConfigMaps
  - 7.1.2. Secrets et leurs limites
- **7.2. Stockage**
  - 7.2.1. Volumes éphémères (`emptyDir`) et `hostPath`
  - 7.2.2. PersistentVolumes et PersistentVolumeClaims
  - 7.2.3. StorageClasses et provisionnement dynamique
- **7.3. Applications à état**
  - 7.3.1. StatefulSets
  - 7.3.2. Une base PostgreSQL dans Kubernetes

### 8. Exploitation et cycle de vie
- **8.1. `kubectl` au quotidien**
  - 8.1.1. `apply`, `get`, `describe`, `logs`, `exec`, `port-forward`
  - 8.1.2. Déclaratif ou impératif
- **8.2. Mises à jour**
  - 8.2.1. Rolling update et stratégies
  - 8.2.2. Historique et *rollback*
- **8.3. Santé et ressources**
  - 8.3.1. Sondes *startup*, *liveness*, *readiness*
  - 8.3.2. *Requests*, *limits* et classes de QoS
  - 8.3.3. Autoscaling horizontal (HPA)
- **8.4. Autres contrôleurs**
  - 8.4.1. DaemonSets
  - 8.4.2. Jobs et CronJobs
- **8.5. Exposer une application**
  - 8.5.1. Ingress et contrôleur Traefik
  - 8.5.2. Gateway API (aperçu)

### 9. Sécurité Kubernetes
- **9.1. Contrôle d'accès**
  - 9.1.1. Authentification, ServiceAccounts
  - 9.1.2. RBAC : Roles, ClusterRoles, Bindings
- **9.2. Sécurité des pods**
  - 9.2.1. `securityContext`
  - 9.2.2. Pod Security Admission (*privileged*, *baseline*, *restricted*)
- **9.3. Réseau**
  - 9.3.1. NetworkPolicies
- **9.4. Chaîne d'approvisionnement**
  - 9.4.1. Images : provenance, scan, registres autorisés
  - 9.4.2. Secrets au repos et gestion externe des secrets

### 10. Dépannage
- **10.1. Méthode**
  - 10.1.1. `get` → `describe` → `logs` → `events`
  - 10.1.2. `kubectl debug` et conteneurs éphémères
- **10.2. Pannes typiques**
  - 10.2.1. `Pending` : ressources, nœuds, volumes
  - 10.2.2. `ImagePullBackOff` et `ErrImagePull`
  - 10.2.3. `CrashLoopBackOff` et `OOMKilled`
  - 10.2.4. Service sans endpoints, Ingress en erreur

### 11. De Docker à Kubernetes, et au-delà
- **11.1. Migrer**
  - 11.1.1. Du `compose.yaml` aux objets Kubernetes : Kompose et ce qu'il faut revoir
  - 11.1.2. `podman kube generate`
- **11.2. Empaqueter**
  - 11.2.1. Helm : charts, *values*, *releases*
  - 11.2.2. Kustomize : base et *overlays*
- **11.3. Étendre Kubernetes**
  - 11.3.1. CustomResourceDefinitions : de nouveaux types d'objets
  - 11.3.2. Opérateurs : PostgreSQL avec CloudNativePG

---

## Projet fil rouge

Déployer l'application `backend` (Node.js) et sa base PostgreSQL : Deployment, StatefulSet, Secret, PVC, Service, Ingress, sondes, limites et `securityContext`.
