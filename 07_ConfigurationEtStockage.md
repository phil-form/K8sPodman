# Chapitre 7 — Configuration et stockage

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - sortir la **configuration** d'une image avec une **ConfigMap**, et l'injecter en variables d'environnement ou en fichiers ;
> - manipuler des **Secrets** en connaissant leurs **limites** (base64, stockage au repos, droits d'accès) ;
> - choisir entre un volume **éphémère** (`emptyDir`) et un volume **persistant** (PV, PVC) ;
> - comprendre le **provisionnement dynamique** par une **StorageClass**, et les conséquences de `local-path` dans k3s ;
> - déployer une application **à état** avec un **StatefulSet**, et y installer une base **PostgreSQL**.

> 💡 Prérequis : [chapitre 6](06_ObjetsFondamentaux.md) (pods, Deployments, Services, Service *headless*). Ce chapitre reprend et approfondit la section 15.3 de la formation Docker avancée. Les commandes se lancent sur **`cp1`**, dans un namespace dédié : `kubectl create namespace ch7`, puis `-n ch7`.

---

## Sommaire

- [Ce qui vit hors de l'image, ce qui vit hors du pod](#ce-qui-vit-hors-de-limage-ce-qui-vit-hors-du-pod)
- [7.1. Configuration](#71-configuration)
  - [7.1.1. ConfigMaps](#711-configmaps)
  - [7.1.2. Secrets et leurs limites](#712-secrets-et-leurs-limites)
- [7.2. Stockage](#72-stockage)
  - [7.2.1. Volumes éphémères (`emptyDir`) et `hostPath`](#721-volumes-éphémères-emptydir-et-hostpath)
  - [7.2.2. PersistentVolumes et PersistentVolumeClaims](#722-persistentvolumes-et-persistentvolumeclaims)
  - [7.2.3. StorageClasses et provisionnement dynamique](#723-storageclasses-et-provisionnement-dynamique)
  - [7.2.4. Un stockage partagé : NFS](#724-un-stockage-partagé--nfs)
- [7.3. Applications à état](#73-applications-à-état)
  - [7.3.1. StatefulSets](#731-statefulsets)
  - [7.3.2. Une base PostgreSQL dans Kubernetes](#732-une-base-postgresql-dans-kubernetes)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Ce qui vit hors de l'image, ce qui vit hors du pod

Au chapitre 6, la boutique tournait sur le cluster, mais avec deux défauts : le mot de passe de la base était **écrit dans les manifestes**, et les données disparaissaient **avec le pod** de PostgreSQL. Ce chapitre corrige les deux, selon deux principes déjà rencontrés avec Podman :

- une **image** est identique dans tous les environnements : ce qui varie (configuration, mots de passe) est fourni **au démarrage** ;
- un **conteneur** est jetable : ce qui doit durer (les données) vit **hors du conteneur**.

```
                     ┌──────────────── Pod ────────────────┐
  ConfigMap ───────► │  variables d'environnement           │
  (non sensible)     │  fichiers montés    /etc/app/…       │
                     │                                      │
  Secret ──────────► │  fichiers montés    /run/secrets/…   │
  (sensible)         │  (ou variables)                      │
                     │                                      │
  PVC ─► PV ───────► │  volume persistant  /var/lib/…/data  │
  (demande) (disque) └──────────────────────────────────────┘
```

Les objets Kubernetes reprennent ceux de Podman, en les rendant **déclaratifs** et **partagés par tout le cluster** :

| Besoin | Podman (chapitres 3 et 4) | Kubernetes |
|---|---|---|
| Configuration non sensible | `-e`, `--env-file`, fichier monté | **ConfigMap** |
| Mot de passe, jeton, clé | `podman secret` (fichier ou variable) | **Secret** |
| Espace de travail jetable | volume anonyme, `--tmpfs` | **`emptyDir`** |
| Dossier de l'hôte | `-v /chemin:/chemin` | **`hostPath`** (à éviter) |
| Données persistantes | `podman volume` (sur **un** hôte) | **PVC** → **PV** (provisionné par une **StorageClass**) |
| Base de données | un conteneur et un volume nommé | **StatefulSet** + `volumeClaimTemplates` |

---

## 7.1. Configuration

### 7.1.1. ConfigMaps

Une **ConfigMap** est un dictionnaire clé → valeur, stocké dans l'API. Une valeur peut être courte (`MESSAGE: "version 1"`) ou être le contenu entier d'un fichier de configuration.

**Créer une ConfigMap**

```bash
# Impératif : à partir de valeurs, ou de fichiers (la clé est le nom du fichier)
kubectl -n ch7 create configmap web-config --from-literal=MESSAGE="version 1" --from-file=app.conf
# Générer le YAML sans rien créer, pour le versionner
kubectl -n ch7 create configmap web-config --from-literal=MESSAGE="version 1" --dry-run=client -o yaml
```

En déclaratif, le manifeste tient en quelques lignes :

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: web-config
data:
  MESSAGE: "version 1"          # une valeur courte
  app.conf: |                   # le contenu d'un fichier
    couleur=bleu
    langue=fr
```

**Trois façons de la consommer**

```yaml
    spec:
      containers:
        - name: lecteur
          image: docker.io/library/alpine:3.22
          command: ["sleep", "infinity"]
          env:
            - name: MESSAGE                # 1. une clé → une variable
              valueFrom:
                configMapKeyRef:
                  name: web-config
                  key: MESSAGE
          # envFrom:                       #    (ou toutes les clés → autant de variables)
          #   - configMapRef:
          #       name: web-config
          volumeMounts:
            - name: config                 # 2. toutes les clés → des fichiers
              mountPath: /etc/app
            - name: config                 # 3. une seule clé → un fichier, par subPath
              mountPath: /etc/seul/app.conf
              subPath: app.conf
      volumes:
        - name: config
          configMap:
            name: web-config
```

```bash
kubectl -n ch7 exec deploy/lecteur -- sh -c 'echo "variable : $MESSAGE"; echo "volume   : $(cat /etc/app/MESSAGE)"; cat /etc/seul/app.conf'
```

```
variable : version 1
volume   : version 1
couleur=bleu
langue=fr
```

| Mode | Syntaxe | Usage typique | Suit les modifications ? |
|---|---|---|---|
| Variable (une clé) | `env[].valueFrom.configMapKeyRef` | un paramètre | **Non** |
| Variables (toutes les clés) | `envFrom[].configMapRef` | une appli « 12 facteurs » | **Non** |
| Volume | `volumes[].configMap` + `volumeMounts` | fichiers de configuration | **Oui**, avec un délai |
| Volume + `subPath` | `volumeMounts[].subPath` | un fichier au milieu d'un dossier existant | **Non** |

> ⚠️ Un volume **remplace** tout le dossier où il est monté. Monter une ConfigMap sur `/etc/nginx` ferait disparaître tous les fichiers d'origine de nginx : soit on monte sur un dossier dédié (`/etc/nginx/conf.d`), soit on monte **un seul fichier** avec `subPath`.

> 💡 Par défaut, un volume `configMap` crée un fichier par clé, nommé comme la clé. La liste `items` permet de ne monter **que certaines clés**, et de choisir leur chemin, sous-dossiers compris :
>
> ```yaml
>       volumes:
>         - name: pages
>           configMap:
>             name: site
>             items:
>               - key: prive.html
>                 path: prive/index.html     # → <point de montage>/prive/index.html
> ```

**Mettre à jour une ConfigMap**

Modifions la ConfigMap pendant que le pod tourne, puis attendons que le fichier change :

```bash
kubectl -n ch7 patch configmap web-config --type merge -p '{"data":{"MESSAGE":"version 2","app.conf":"couleur=rouge\nlangue=fr\n"}}'
date +%T
for i in $(seq 1 40); do
  if kubectl -n ch7 exec deploy/lecteur -- cat /etc/app/MESSAGE | grep -q 'version 2'; then break; fi
  sleep 3
done
date +%T
kubectl -n ch7 exec deploy/lecteur -- sh -c 'echo "variable : $MESSAGE"; echo "volume   : $(cat /etc/app/MESSAGE)"; echo "subPath  : $(head -1 /etc/seul/app.conf)"'
```

```
configmap/web-config patched
13:30:57
13:31:53
variable : version 1
volume   : version 2
subPath  : couleur=bleu
```

Le volume a suivi la modification **56 secondes** plus tard (entre une et deux minutes selon les essais : le kubelet resynchronise périodiquement les volumes, et garde la ConfigMap en cache). La variable et le fichier en `subPath`, eux, **n'ont pas bougé** : ils sont fixés à la création du conteneur. Pour qu'ils changent, il faut **recréer les pods** :

```bash
kubectl -n ch7 rollout restart deploy/lecteur
kubectl -n ch7 rollout status deploy/lecteur --timeout=60s
kubectl -n ch7 exec deploy/lecteur -- sh -c 'echo "variable : $MESSAGE"; echo "subPath  : $(head -1 /etc/seul/app.conf)"'
```

```
deployment.apps/lecteur restarted
deployment "lecteur" successfully rolled out
variable : version 2
subPath  : couleur=rouge
```

Comment le kubelet change-t-il les fichiers « d'un coup » ? Le volume est un jeu de **liens symboliques** :

```bash
kubectl -n ch7 exec deploy/lecteur -- ls -la /etc/app
```

```
drwxr-xr-x    2 root     root          4096 Dec 14 13:30 ..2026_12_14_13_30_43.981675786
lrwxrwxrwx    1 root     root            31 Dec 14 13:30 ..data -> ..2026_12_14_13_30_43.981675786
lrwxrwxrwx    1 root     root            14 Dec 14 13:30 MESSAGE -> ..data/MESSAGE
lrwxrwxrwx    1 root     root            15 Dec 14 13:30 app.conf -> ..data/app.conf
```

Le kubelet écrit la nouvelle version dans un nouveau dossier horodaté, puis fait pointer `..data` dessus : l'application ne lit jamais un fichier à moitié écrit.

> 📌 Que le fichier change ne suffit pas : l'**application** doit le relire. nginx, PostgreSQL ou la plupart des applications Node.js lisent leur configuration **au démarrage** seulement. Dans la pratique, on fait presque toujours un `kubectl rollout restart` après avoir modifié une ConfigMap (les outils comme Helm ou Kustomize, chapitre 11, le déclenchent automatiquement en changeant le nom ou une annotation).

> 💡 `immutable: true` dans une ConfigMap (ou un Secret) interdit toute modification ultérieure : il faut créer une nouvelle ConfigMap (`web-config-v2`) et y faire pointer le Deployment. On évite ainsi les changements « silencieux » et on soulage le kubelet, qui n'a plus à surveiller l'objet.

> ⚠️ Une ConfigMap est limitée à **1 Mio**, et elle doit exister **avant** le pod : un pod qui référence une ConfigMap absente reste en `CreateContainerConfigError` (variable) ou `ContainerCreating` (volume), sauf si la référence est marquée `optional: true`.

---

### 7.1.2. Secrets et leurs limites

Un **Secret** s'utilise exactement comme une ConfigMap (`secretKeyRef`, `secretRef`, volume `secret`), mais pour les données **sensibles**. Kubernetes le traite un peu différemment : monté en mémoire (tmpfs) sur le nœud, envoyé uniquement aux nœuds dont un pod l'utilise, masqué dans `kubectl describe`.

**Les types de Secret**

| Type | Contenu | Créé par |
|---|---|---|
| `Opaque` | clés libres (mots de passe, jetons…) | `kubectl create secret generic` |
| `kubernetes.io/dockerconfigjson` | identifiants d'un registre privé | `kubectl create secret docker-registry` |
| `kubernetes.io/tls` | certificat et clé privée (`tls.crt`, `tls.key`) | `kubectl create secret tls` |
| `kubernetes.io/basic-auth`, `ssh-auth` | identifiant et mot de passe, clé SSH | manifeste |
| `kubernetes.io/service-account-token` | jeton d'un ServiceAccount (chapitre 9) | Kubernetes |

**base64 n'est pas un chiffrement**

```bash
kubectl -n ch7 create secret generic db-mdp --from-literal=mot-de-passe=Tres-Secret-2026
kubectl -n ch7 get secret db-mdp -o jsonpath='{.data.mot-de-passe}{"\n"}'
kubectl -n ch7 get secret db-mdp -o jsonpath='{.data.mot-de-passe}' | base64 -d; echo
```

```
secret/db-mdp created
VHJlcy1TZWNyZXQtMjAyNg==
Tres-Secret-2026
```

Les valeurs du champ `data` sont **encodées** en base64 (pour pouvoir stocker des données binaires, une clé privée par exemple), pas chiffrées : n'importe qui ayant le droit de **lire** le Secret dans l'API en connaît la valeur. La protection d'un Secret repose donc d'abord sur le **contrôle d'accès** : qui a le droit de faire `get secret` dans ce namespace ? C'est le rôle du **RBAC** (chapitre 9).

**`stringData` : écrire en clair**

Pour éviter d'encoder à la main, le champ `stringData` accepte des valeurs en clair ; l'API les encode et les range dans `data` :

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: api-creds
type: Opaque
stringData:
  utilisateur: boutique
  mot-de-passe: "Mdp-Boutique-2026"
```

```bash
kubectl -n ch7 apply -f secret.yaml
kubectl -n ch7 get secret api-creds -o yaml | head -10
```

```
apiVersion: v1
data:
  mot-de-passe: TWRwLUJvdXRpcXVlLTIwMjY=
  utilisateur: Ym91dGlxdWU=
kind: Secret
metadata:
  annotations:
    kubectl.kubernetes.io/last-applied-configuration: |
      {"apiVersion":"v1","kind":"Secret","metadata":{"annotations":{},"name":"api-creds","namespace":"ch7"},"stringData":{"mot-de-passe":"Mdp-Boutique-2026","utilisateur":"boutique"},"type":"Opaque"}
```

> ⚠️ Surprise : `kubectl apply` garde une copie du manifeste dans l'annotation `last-applied-configuration`… **`stringData` compris, en clair**. Pour un Secret, préférez `kubectl create secret …` ou `kubectl apply --server-side`, qui n'ajoute pas cette annotation. Et surtout, un manifeste de Secret avec de vraies valeurs **ne se versionne pas dans Git** (solutions au chapitre 9 : Sealed Secrets, External Secrets, SOPS).

**Consommer un Secret : variable ou fichier**

```yaml
      envFrom:
        - secretRef:
            name: api-creds
          prefix: API_                 # API_utilisateur, API_mot-de-passe
      volumeMounts:
        - name: creds
          mountPath: /run/secrets/api
          readOnly: true
  volumes:
    - name: creds
      secret:
        secretName: api-creds
        defaultMode: 0400              # lecture seule pour le propriétaire
```

```bash
kubectl -n ch7 exec coffre -- sh -c 'env | grep API_; ls -lL /run/secrets/api; mount | grep /run/secrets/api'
```

```
API_mot-de-passe=Mdp-Boutique-2026
API_utilisateur=boutique
total 8
-r--------    1 root     root            17 Dec 14 13:32 mot-de-passe
-r--------    1 root     root             8 Dec 14 13:32 utilisateur
tmpfs on /run/secrets/api type tmpfs (ro,relatime,size=2021028k,inode64,noswap)
```

Le **fichier** est la forme à préférer, comme avec `podman secret` au chapitre 3 :

| | Variable d'environnement | Fichier monté |
|---|---|---|
| Visible dans | `env`, `/proc/<pid>/environ`, journaux d'une appli qui affiche sa configuration, processus enfants | le fichier seulement (droits `0400`) |
| Mise à jour | jamais (recréer le pod) | automatique, avec un délai |
| Support par les images | universel | variables `*_FILE` (images officielles : `POSTGRES_PASSWORD_FILE`…) ou code applicatif |

> 💡 Les clés deviennent des noms de variables : `API_mot-de-passe` existe, mais aucun shell ne peut la lire par `$API_mot-de-passe` (le tiret est interdit dans un nom de variable). Pour des variables, choisissez des clés `EN_MAJUSCULES`.

**Secret de registre**

Pour tirer une image d'un registre privé, le kubelet a besoin d'identifiants : un Secret de type `dockerconfigjson`, référencé par le pod (ou par son ServiceAccount).

*/!\ Ne jamais passer de secrets dans la cli* 

```bash
kubectl -n ch7 create secret docker-registry registre-prive --docker-server=registry.exemple.be --docker-username=ci --docker-password=Jeton-2026
kubectl -n ch7 get secrets
```

```
secret/registre-prive created
NAME             TYPE                             DATA   AGE
api-creds        Opaque                           2      10s
db-mdp           Opaque                           1      24s
registre-prive   kubernetes.io/dockerconfigjson   1      2s
```

```yaml
spec:
  imagePullSecrets:
    - name: registre-prive
  containers:
    - name: app
      image: registry.exemple.be/equipe/app:1.4
```

> 📌 Le registre du labo `cp1:5000` n'a pas besoin de Secret : il est déclaré sans authentification dans `/etc/rancher/k3s/registries.yaml` sur chaque nœud (chapitre 5).

**Chiffrement au repos**

Où le Secret est-il stocké ? Dans la base du cluster : **etcd** en général, une base **SQLite** dans `/var/lib/rancher/k3s/server/db/` pour notre k3s à un seul serveur. Sans configuration particulière, les Secrets y sont stockés **en clair** : une sauvegarde de cette base, ou un accès root au nœud du plan de contrôle, donne accès à tous les Secrets du cluster.

```bash
sudo k3s secrets-encrypt status
```

```
Encryption Status: Disabled, no configuration file found
```

Kubernetes sait **chiffrer** les Secrets avant de les écrire (*encryption at rest*), avec une clé stockée sur le plan de contrôle. Dans k3s, cela s'active à l'installation du serveur par l'option `--secrets-encryption` (ou `secrets-encryption: true` dans `/etc/rancher/k3s/config.yaml`) ; la commande `k3s secrets-encrypt` permet ensuite de vérifier l'état, de faire tourner la clé et de rechiffrer les Secrets existants. Le chiffrement au repos protège la **base** et ses **sauvegardes**, pas l'**API** : un utilisateur autorisé à lire un Secret le lit toujours en clair.

> ⚠️ Récapitulons les limites d'un Secret Kubernetes « de base » : encodé et non chiffré dans l'API, stocké en clair dans la base sans chiffrement au repos, lisible par tout utilisateur qui a le droit `get` sur les Secrets du namespace **ou** le droit de créer un pod qui le monte. « Secret » désigne un **type d'objet**, pas une garantie. La protection se construit : RBAC, chiffrement au repos, gestionnaire externe (Vault, OpenBao, Sealed Secrets…) — voir chapitre 9.

---

## 7.2. Stockage

Le système de fichiers d'un conteneur disparaît avec lui. Kubernetes propose deux familles de volumes :

```
  Volumes ÉPHÉMÈRES (liés au pod)            Volumes PERSISTANTS (indépendants du pod)
  ──────────────────────────────             ─────────────────────────────────────────
  emptyDir    : dossier vide, créé           PVC  : « je veux 1 Gi en ReadWriteOnce »
                et détruit avec le pod         │
  configMap,  : vus en 7.1                     ▼  liaison (binding)
  secret                                     PV   : un disque réel (dossier local,
                                                    NFS, disque cloud…), créé à la
                                                    main ou par une StorageClass
```

### 7.2.1. Volumes éphémères (`emptyDir`) et `hostPath`

**`emptyDir`**

Un `emptyDir` est un dossier **vide** créé au démarrage du pod, partagé entre ses conteneurs, et **supprimé** avec le pod. Il survit au redémarrage d'un **conteneur** (même pod), pas à la recréation du **pod**.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: partage
spec:
  containers:
    - name: ecrivain
      image: docker.io/library/alpine:3.22
      command: ["sh", "-c", "while true; do date +%T >> /partage/heures.txt; sleep 5; done"]
      volumeMounts:
        - name: partage
          mountPath: /partage
    - name: lecteur
      image: docker.io/library/alpine:3.22
      command: ["sleep", "infinity"]
      volumeMounts:
        - name: partage
          mountPath: /donnees
          readOnly: true
  volumes:
    - name: partage
      emptyDir:
        sizeLimit: 50Mi         # au-delà, le pod est évincé
```

```bash
kubectl -n ch7 exec partage -c lecteur -- cat /donnees/heures.txt
kubectl -n ch7 exec partage -c lecteur -- touch /donnees/essai
kubectl -n ch7 delete pod partage
kubectl -n ch7 apply -f partage.yaml
kubectl -n ch7 exec partage -c lecteur -- cat /donnees/heures.txt
```

```
13:33:14
13:33:19
13:33:24
13:33:29
touch: /donnees/essai: Read-only file system
command terminated with exit code 1
pod "partage" deleted from ch7 namespace
pod/partage created
13:33:40
```

Le nouveau pod repart d'un fichier **vide** : les heures précédentes ont disparu avec l'ancien pod. Sur le nœud, l'`emptyDir` est un dossier sous `/var/lib/kubelet/pods/<uid-du-pod>/volumes/`, supprimé par le kubelet avec le pod.

Usages : cache, fichiers temporaires, échange entre un *sidecar* et le conteneur principal (chapitre 6), fichiers produits par un *init container*. Avec `medium: Memory`, il est créé en RAM (tmpfs), et sa taille compte dans la mémoire du conteneur.

**`hostPath`**

Un volume `hostPath` monte un **dossier du nœud** dans le conteneur, comme `-v /chemin:/chemin` avec Podman. C'est tentant, mais c'est presque toujours une **mauvaise idée** pour une application :

- **lié au nœud** : si le pod est recréé sur un autre nœud, il retrouve un autre dossier (vide, ou celui d'un autre) ; rien ne l'empêche de « changer de disque » sans prévenir ;
- **dangereux** : le conteneur accède directement au système de fichiers de l'hôte, avec les droits de son utilisateur (souvent root). Monter un dossier système, c'est donner au conteneur la main sur le **nœud**, et à travers lui sur le cluster ;
- **non géré** : pas de taille, pas de nettoyage, pas de sauvegarde.

`hostPath` est réservé aux composants **système** qui doivent voir le nœud (agents de journaux, de supervision, le plugin réseau, `local-path-provisioner` lui-même), généralement déployés en DaemonSet (chapitre 8). C'est d'ailleurs pourquoi le niveau de sécurité `baseline` de Pod Security (chapitre 9) **interdit** `hostPath` aux applications.

> ⚠️ Avec Podman rootless (chapitre 2), un bind mount reste limité par les droits de l'utilisateur. Dans Kubernetes, le kubelet et le runtime tournent en **root** : un `hostPath` n'a pas ce garde-fou.

---

### 7.2.2. PersistentVolumes et PersistentVolumeClaims

Kubernetes sépare le **besoin** du **stockage réel**, et donc les rôles :

| Objet | Portée | Qui l'écrit | Contenu |
|---|---|---|---|
| **PersistentVolumeClaim** (PVC) | namespace | le **développeur** | « il me faut 100 Mi, accessibles en écriture par un nœud » |
| **PersistentVolume** (PV) | cluster | l'**administrateur**, ou une **StorageClass** | « voici un disque : où il est, sa taille, ses modes d'accès » |
| **StorageClass** | cluster | l'administrateur | « comment créer un PV à la demande » |

Le pod ne parle **que** de la PVC (`persistentVolumeClaim.claimName`) : il ne sait pas si le disque est local, NFS ou dans le cloud. Le même manifeste fonctionne sur le labo et en production.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: donnees
spec:
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 100Mi
  # storageClassName absent : classe par défaut du cluster (local-path dans k3s)
---
# … dans le template du pod :
      volumes:
        - name: donnees
          persistentVolumeClaim:
            claimName: donnees
```

**Modes d'accès**

| Mode | Abréviation | Signification |
|---|---|---|
| `ReadWriteOnce` | RWO | lecture-écriture par **un seul nœud** (plusieurs pods de ce nœud peuvent l'utiliser) |
| `ReadWriteOncePod` | RWOP | lecture-écriture par **un seul pod** du cluster |
| `ReadOnlyMany` | ROX | lecture seule par plusieurs nœuds |
| `ReadWriteMany` | RWX | lecture-écriture par plusieurs nœuds (NFS, CephFS, Longhorn RWX…) |

> 📌 Le mode d'accès décrit ce que le **stockage** sait faire, pas une règle que Kubernetes ajoute : un disque local ou un disque cloud n'est que RWO. Pour partager des fichiers entre les pods de plusieurs nœuds, il faut un stockage réseau (RWX).

**Cycle de vie d'un PV et `reclaimPolicy`**

```
   Available ──(PVC compatible)──► Bound ──(PVC supprimée)──► Released
   (libre)                        (lié à UNE PVC)                 │
                                                                  ├─ reclaimPolicy: Delete → PV et données supprimés
                                                                  └─ reclaimPolicy: Retain → PV et données gardés ;
                                                                     l'administrateur décide (le PV n'est pas réutilisé)
```

Démonstration avec un PV créé **à la main** (provisionnement **statique**), en `Retain` :

```yaml
apiVersion: v1
kind: PersistentVolume
metadata:
  name: ch7-pv-manuel
  labels:
    formation: demo
spec:
  capacity:
    storage: 1Gi
  accessModes: ["ReadWriteOnce"]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ""          # aucune classe : pas de provisionnement dynamique
  hostPath:                     # pour le labo ; en production : nfs, csi…
    path: /srv/ch7-pv-manuel
    type: DirectoryOrCreate
  nodeAffinity:                 # un dossier local n'existe que sur un nœud
    required:
      nodeSelectorTerms:
        - matchExpressions:
            - key: kubernetes.io/hostname
              operator: In
              values: ["cp1"]
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: manuel
spec:
  storageClassName: ""
  volumeName: ch7-pv-manuel     # réclame CE PV
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 500Mi
```

```bash
kubectl -n ch7 apply -f pv-manuel.yaml
kubectl get pv ch7-pv-manuel
kubectl -n ch7 get pvc manuel
kubectl -n ch7 delete pvc manuel
kubectl get pv ch7-pv-manuel
```

```
persistentvolume/ch7-pv-manuel created
persistentvolumeclaim/manuel created
NAME            CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS   CLAIM        STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
ch7-pv-manuel   1Gi        RWO            Retain           Bound    ch7/manuel                  <unset>                          5s
NAME     STATUS   VOLUME          CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
manuel   Bound    ch7-pv-manuel   1Gi        RWO                           <unset>                 6s
persistentvolumeclaim "manuel" deleted from ch7 namespace
NAME            CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS     CLAIM        STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
ch7-pv-manuel   1Gi        RWO            Retain           Released   ch7/manuel                  <unset>                          13s
```

Deux constats :

- la PVC demandait 500 Mi et a reçu **1 Gi** : un PV est attribué **en entier** à **une seule** PVC ;
- après suppression de la PVC, le PV est `Released` : les données sont conservées, mais le PV garde la trace de son ancienne PVC (`claimRef`) et **refuse** toute nouvelle PVC. Une PVC recréée sous le même nom reste `Pending` avec l'événement `volume "ch7-pv-manuel" already bound to a different claim`. L'administrateur récupère ou efface les données, puis supprime le PV, ou retire son `claimRef` pour le remettre en service : `kubectl patch pv ch7-pv-manuel --type json -p '[{"op":"remove","path":"/spec/claimRef"}]'` le fait repasser `Available`, et la PVC en attente s'y lie (au bout de 20 secondes lors de nos essais).

> 💡 Le provisionnement statique oblige l'administrateur à préparer des PV **à l'avance**, de la bonne taille. En pratique, on ne le fait presque plus : c'est le rôle des StorageClasses.

---

### 7.2.3. StorageClasses et provisionnement dynamique

Une **StorageClass** décrit **comment créer** un PV quand une PVC le demande. Un composant, le **provisionneur** (en général un pilote **CSI** : *Container Storage Interface*), crée le disque réel, puis le PV correspondant.

```bash
kubectl get storageclass
```

```
NAME                   PROVISIONER             RECLAIMPOLICY   VOLUMEBINDINGMODE      ALLOWVOLUMEEXPANSION   AGE
local-path (default)   rancher.io/local-path   Delete          WaitForFirstConsumer   false                  3h18m
```

k3s installe une seule classe, **`local-path`**, marquée **par défaut** (toute PVC sans `storageClassName` l'utilise). Son provisionneur, `local-path-provisioner` (un pod de `kube-system`), crée un simple **dossier** sur le disque du nœud.

**`WaitForFirstConsumer` : attendre le premier pod**

```bash
kubectl -n ch7 apply -f pvc.yaml
kubectl -n ch7 get pvc donnees
kubectl -n ch7 describe pvc donnees | sed -n '/^Events/,$p'
```

```
persistentvolumeclaim/donnees created
NAME      STATUS    VOLUME   CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
donnees   Pending                                      local-path     <unset>                 2s
Events:
  Type    Reason                Age              From                         Message
  ----    ------                ----             ----                         -------
  Normal  WaitForFirstConsumer  3s (x2 over 4s)  persistentvolume-controller  waiting for first consumer to be created before binding
```

La PVC reste `Pending` : **c'est normal**. Un dossier local n'existe que sur un nœud ; si le volume était créé tout de suite, il le serait peut-être sur un nœud où le pod ne pourra pas aller. Avec `WaitForFirstConsumer`, on attend que le **scheduler** choisisse le nœud du premier pod, **puis** on crée le volume sur ce nœud. (L'autre mode, `Immediate`, convient aux stockages réseau accessibles de partout.)

Appliquons un Deployment `notes` qui utilise la PVC (placé sur `cp1` par un `nodeSelector`, pour la démonstration) :

```bash
kubectl -n ch7 apply -f notes.yaml
kubectl -n ch7 rollout status deploy/notes --timeout=90s
kubectl -n ch7 get pvc donnees
kubectl get pv
```

```
deployment.apps/notes created
Waiting for deployment "notes" rollout to finish: 0 of 1 updated replicas are available...
deployment "notes" successfully rolled out
NAME      STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
donnees   Bound    pvc-9d84988e-2d6c-439e-b350-394620e7e4b8   100Mi      RWO            local-path     <unset>                 13s
NAME                                       CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS   CLAIM         STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
pvc-9d84988e-2d6c-439e-b350-394620e7e4b8   100Mi      RWO            Delete           Bound    ch7/donnees   local-path     <unset>                          6s
```

Le PV a été **créé** pour cette PVC (son nom reprend l'UID de la PVC). Les événements de la PVC racontent l'échange : `ExternalProvisioning`, `Provisioning`, `ProvisioningSucceeded`.

**Où sont les données ?**

```bash
kubectl get pv -o yaml | sed -n '/^  spec:/,/^  status:/p'
```

```yaml
  spec:
    accessModes:
    - ReadWriteOnce
    capacity:
      storage: 100Mi
    claimRef:
      apiVersion: v1
      kind: PersistentVolumeClaim
      name: donnees
      namespace: ch7
    local:
      path: /var/lib/rancher/k3s/storage/pvc-0e19efb0-846f-4cab-8703-0d3c01b46dd8_ch7_donnees
    nodeAffinity:
      required:
        nodeSelectorTerms:
        - matchExpressions:
          - key: kubernetes.io/hostname
            operator: In
            values:
            - node1
    persistentVolumeReclaimPolicy: Delete
    storageClassName: local-path
    volumeMode: Filesystem
```

(Sortie relevée lors d'un essai où le pod avait été placé sur `node1`.) Le volume est le dossier `/var/lib/rancher/k3s/storage/pvc-<uid>_<namespace>_<pvc>` **du nœud** ; l'administrateur du nœud y retrouve les fichiers écrits par le pod :

```bash
kubectl -n ch7 exec deploy/notes -- sh -c 'echo "note importante" > /data/note.txt; df -h /data'
sudo sh -c 'cat /var/lib/rancher/k3s/storage/*_ch7_donnees/note.txt'      # sur cp1, nœud du volume
```

```
Filesystem                Size      Used Available Use% Mounted on
/dev/mapper/debian--13--vg-root
                         58.8G      9.3G     46.5G  17% /data
note importante
```

> ⚠️ Les 100 Mi demandés ne sont **pas** un quota : `df` montre le disque entier du nœud (58,8 G), et le pod peut le remplir. `local-path` ne gère pas non plus l'agrandissement (`ALLOWVOLUMEEXPANSION false`), ni les instantanés.

**Le volume attache le pod à son nœud**

La `nodeAffinity` du PV s'impose à **tous** les pods qui utilisent la PVC. Supprimer le pod le fait revenir sur le même nœud, avec ses données ; lui imposer un autre nœud le bloque :

```bash
kubectl -n ch7 delete pod -l app=notes
kubectl -n ch7 exec deploy/notes -- cat /data/note.txt
kubectl -n ch7 patch deploy notes -p '{"spec":{"template":{"spec":{"nodeSelector":{"kubernetes.io/hostname":"node2"}}}}}'
kubectl -n ch7 get pods -l app=notes -o wide
kubectl -n ch7 get events --field-selector reason=FailedScheduling -o custom-columns=MESSAGE:.message | tail -1
```

```
note importante
deployment.apps/notes patched
NAME                     READY   STATUS    RESTARTS   AGE   IP            NODE     NOMINATED NODE   READINESS GATES
notes-5c688955f6-c79vb   0/1     Pending   0          8s    <none>        <none>   <none>           <none>
notes-74887dbc4d-wdqjg   1/1     Running   0          16s   10.42.0.117   cp1      <none>           <none>
0/3 nodes are available: 1 node(s) didn't match PersistentVolume's node affinity, 2 node(s) didn't match Pod's node affinity/selector. preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
```

Le nouveau pod reste `Pending` : le seul nœud autorisé par le PV (`cp1`) n'est pas celui demandé (`node2`). Il en irait de même si `cp1` **tombait en panne** : le pod ne pourrait être recréé nulle part, et les données resteraient sur le disque de `cp1`.

```
  local-path (k3s, labo)                         stockage réseau (production)
  ──────────────────────                         ────────────────────────────
  node1        node2        cp1                  node1        node2        cp1
  ┌─────┐      ┌─────┐      ┌─────┐              ┌─────┐      ┌─────┐      ┌─────┐
  │ pod │      │     │      │     │              │ pod │ ───► │ pod │      │     │
  │  │  │      │     │      │     │              └──┬──┘      └──┬──┘      └─────┘
  │ dossier    │     │      │     │                 └─────┬──────┘ (rattaché au
  └─────┘      └─────┘      └─────┘                       ▼        nouveau nœud)
  le pod ne peut PAS changer de nœud              disque cloud, Longhorn, Ceph, NFS
```

**Suppression : `reclaimPolicy: Delete`**

```bash
kubectl -n ch7 delete deploy notes
kubectl -n ch7 delete pvc donnees
kubectl get pv
sudo ls /var/lib/rancher/k3s/storage/
```

```
deployment.apps "notes" deleted from ch7 namespace
persistentvolumeclaim "donnees" deleted from ch7 namespace
No resources found
```

Supprimer la PVC a supprimé le PV **et** le dossier (le provisionneur lance un pod `helper-pod-delete-pvc-…` sur le nœud pour l'effacer). C'est le comportement par défaut d'une StorageClass : `reclaimPolicy: Delete`.

> ⚠️ `kubectl delete namespace` supprime toutes ses PVC… donc, en `Delete`, **toutes les données** du namespace. Pour une base de production, on utilise une StorageClass en `Retain`, ou on passe le PV en `Retain` après coup : `kubectl patch pv <nom> -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'`.

**En production**

`local-path` est parfait pour un labo ou un nœud unique. Sur un vrai cluster, on installe un stockage qui suit les pods : pilote **CSI** du fournisseur cloud (disques EBS, Azure Disk, Persistent Disk…), **Longhorn** (stockage répliqué entre les nœuds, de l'éditeur de k3s), **Rook-Ceph**, ou **NFS** pour du RWX simple (section suivante). Chacun apporte sa StorageClass ; il suffit de changer `storageClassName` dans la PVC.

---

### 7.2.4. Un stockage partagé : NFS

`local-path` attache chaque volume à **un** nœud, en `ReadWriteOnce`. Pour que des pods de **plusieurs** nœuds partagent les mêmes fichiers (images téléversées, fichiers d'un CMS, dépôt commun), il faut un stockage **réseau** en `ReadWriteMany` (RWX). Le plus simple est **NFS**. Dans le labo, `cp1` est aussi serveur NFS (export `/srv/nfs`, chapitre 3) ; les trois nœuds ont le client (`nfs-common`).

```
   node1               node2               cp1                     cp1 (serveur NFS)
  ┌────────┐          ┌────────┐          ┌────────┐              ┌──────────────────┐
  │ pod    │          │ pod    │          │ pod    │              │ /srv/nfs/k8s     │
  │/partage│          │/partage│          │/partage│              │   journal.txt    │
  └───┬────┘          └───┬────┘          └───┬────┘              │   pvc-<uid>/ …   │
      │ montage par le kubelet de chaque nœud (mount.nfs)          └────────▲─────────┘
      └───────────────────┴───────────────────┴───────────── NFS ───────────┘
```

**Provisionnement statique : un PV `nfs`**

Kubernetes sait monter un partage NFS sans aucun ajout : le PV décrit le serveur et le chemin.

```yaml
apiVersion: v1
kind: PersistentVolume
metadata:
  name: ch7-nfs
  labels:
    formation: demo
spec:
  capacity:
    storage: 1Gi
  accessModes: ["ReadWriteMany"]   # plusieurs nœuds, en lecture-écriture
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ""
  mountOptions: ["nfsvers=4.2"]
  nfs:
    server: 192.168.56.121
    path: /srv/nfs/k8s
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: partage
spec:
  storageClassName: ""
  volumeName: ch7-nfs
  accessModes: ["ReadWriteMany"]
  resources:
    requests:
      storage: 1Gi
```

Un Deployment `journal` de **trois** répliques, réparties sur les trois nœuds (`topologySpreadConstraints`, au plus un pod d'écart entre nœuds), écrit dans le **même** fichier `/partage/journal.txt` : l'heure, son nœud (Downward API, chapitre 6) et son nom.

```bash
kubectl -n ch7 apply -f pv-nfs.yaml
kubectl -n ch7 apply -f journal.yaml
kubectl -n ch7 get pods -l app=journal -o wide
kubectl -n ch7 exec deploy/journal -- tail -6 /partage/journal.txt
ls -ln /srv/nfs/k8s                                   # sur cp1, le serveur
```

```
NAME                       READY   STATUS    RESTARTS   AGE   IP           NODE    NOMINATED NODE   READINESS GATES
journal-6b7698b8d9-r8624   1/1     Running   0          10s   10.42.1.5    node1   <none>           <none>
journal-6b7698b8d9-s66kf   1/1     Running   0          10s   10.42.0.11   cp1     <none>           <none>
journal-6b7698b8d9-xtv5c   1/1     Running   0          10s   10.42.2.8    node2   <none>           <none>
10:31:31 node1 journal-6b7698b8d9-r8624
10:31:31 node2 journal-6b7698b8d9-xtv5c
10:31:31 cp1 journal-6b7698b8d9-s66kf
10:31:36 node1 journal-6b7698b8d9-r8624
10:31:36 node2 journal-6b7698b8d9-xtv5c
10:31:36 cp1 journal-6b7698b8d9-s66kf
total 4
-rw-r--r-- 1 65534 65534 944 Dec 15 10:31 journal.txt
```

Trois nœuds écrivent dans le même fichier, et le PV n'a **pas** de `nodeAffinity` : un pod recréé peut aller sur n'importe quel nœud. Le fichier appartient à `65534` (`nobody`) : les conteneurs tournent en root, que le serveur **écrase** (`root_squash`, chapitre 3).

> ⚠️ Le kubelet monte le partage avec la commande `mount.nfs` **du nœud** : sans le paquet `nfs-common` (Debian) ou `nfs-utils` (Red Hat) sur **chaque** nœud, le pod reste `ContainerCreating` avec un événement `FailedMount`.

> 📌 Un pod peut aussi déclarer directement `volumes: - name: x  nfs: {server: …, path: …}`, sans PV ni PVC. C'est à éviter pour une application : le manifeste dépend alors du serveur, ce que la PVC sert justement à cacher.

**Provisionnement dynamique : le pilote CSI NFS**

Comme pour `local-path`, on évite de préparer les PV à la main : le **pilote CSI NFS** (`csi-driver-nfs`, projet Kubernetes SIG Storage) crée, pour chaque PVC, un **sous-dossier** du partage et le PV correspondant. Il s'installe avec Helm (chapitre 11) : un contrôleur (création et suppression des dossiers) et un DaemonSet (montage sur chaque nœud).

```bash
helm install csi-nfs csi-driver-nfs-4.13.6.tgz -n csi-nfs --create-namespace --set controller.replicas=1 --wait
```

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: nfs
provisioner: nfs.csi.k8s.io
parameters:
  server: 192.168.56.121
  share: /srv/nfs/k8s
  mountPermissions: "0777"          # voir ci-dessous
reclaimPolicy: Delete
volumeBindingMode: Immediate        # stockage réseau : joignable de tous les nœuds
mountOptions: ["nfsvers=4.2"]
```

```
NAME                   PROVISIONER             RECLAIMPOLICY   VOLUMEBINDINGMODE      ALLOWVOLUMEEXPANSION   AGE
local-path (default)   rancher.io/local-path   Delete          WaitForFirstConsumer   false                  146m
nfs                    nfs.csi.k8s.io          Delete          Immediate              false                  6s
```

Une PVC `storageClassName: nfs`, `accessModes: ["ReadWriteMany"]` est liée **aussitôt** (`Immediate` : pas besoin d'attendre le choix d'un nœud), et un dossier `pvc-<uid>` apparaît sur le serveur ; il est supprimé avec la PVC (`reclaimPolicy: Delete`).

**Pod non root et `root_squash`**

Sans `mountPermissions`, le pilote crée le dossier en `0755`. Le pilote travaillant en root, écrasé en `nobody`, le dossier appartient à `nobody` : un pod **non root** (`runAsUser: 1000`) ne peut pas y écrire.

```
total 8
drwxr-xr-x 2 65534 65534 4096 Dec 15 10:32 pvc-d8e2b341-dbe0-4e8b-a60b-e236c92fed27
1000
touch: /medias/essai: Permission denied
```

Avec `mountPermissions: "0777"`, le dossier est créé en `drwxrwxrwx` et le pod écrit :

```
1000
total 0
-rw-r--r--    1 1000     65534            0 Dec 15 10:33 essai
```

> ⚠️ Les paramètres d'une StorageClass sont **immuables** (`parameters: Invalid value: null: field is immutable`) : pour les changer, on supprime la classe et on la recrée ; les PV déjà créés ne changent pas. Et la bonne correction est **côté stockage** : on ne désactive pas `root_squash` (`no_root_squash`) pour arranger une application.

**Limites de NFS**

- **Pas de quota** : `df` montre le disque du serveur, comme avec `local-path`.
- **Un serveur unique** : s'il tombe, tous les pods qui l'utilisent sont bloqués (montage `hard` : les accès attendent le retour du serveur).
- **Pas pour une base de données** : verrous, performances et comportement en cas de coupure réseau en font un mauvais choix (la documentation de PostgreSQL détaille les précautions qu'il exigerait). Une base garde un volume RWO (disque local ou bloc) et se réplique elle-même (chapitre 11, CloudNativePG).
- **Sécurité** : l'export est ouvert à un réseau, sans authentification forte (`sec=sys` : le serveur croit l'UID annoncé par le client). On le réserve au réseau des nœuds.

---

## 7.3. Applications à état

### 7.3.1. StatefulSets

Un Deployment considère ses pods comme **interchangeables** : noms aléatoires (`web-6d8785cbd7-x7k2p`), démarrage simultané, tous partagent la **même** PVC. C'est parfait pour une API sans état, pas pour une base de données, où chaque instance a **ses** données et souvent **un rôle** (primaire, réplique).

Le **StatefulSet** donne à chaque pod une **identité stable** :

| | Deployment | StatefulSet |
|---|---|---|
| Noms des pods | aléatoires | **ordinaux** : `web-0`, `web-1`, `web-2` |
| Démarrage | tous ensemble | **dans l'ordre**, chacun attend que le précédent soit prêt |
| Arrêt, mise à l'échelle vers le bas | au hasard | dans l'ordre **inverse** (le plus grand ordinal d'abord) |
| Stockage | une PVC partagée (ou aucune) | **une PVC par pod** (`volumeClaimTemplates`) |
| DNS | le nom du Service | en plus, **un nom par pod** via un Service *headless* |
| Pod recréé | nouveau nom, nouveau volume possible | **même nom, même PVC** |

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  clusterIP: None          # Service headless : un nom DNS par pod
  selector:
    app: web
  ports:
    - port: 80
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: web
spec:
  serviceName: web         # le Service headless qui donne les noms DNS
  replicas: 3
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: nginx
          image: docker.io/library/nginx:1.28-alpine
          volumeMounts:
            - name: www
              mountPath: /usr/share/nginx/html
  volumeClaimTemplates:    # un PVC par pod : www-web-0, www-web-1…
    - metadata:
        name: www
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 50Mi
```

**Démarrage ordonné**

En relevant les pods toutes les deux secondes après `kubectl apply` :

```
web-0   0/1   Pending   0     4s
--
web-0   1/1   Running   0     6s
web-1   0/1   Pending   0     1s
--
web-0   1/1   Running             0     8s
web-1   0/1   ContainerCreating   0     3s
--
web-0   1/1   Running   0     10s
web-1   1/1   Running   0     5s
web-2   0/1   Pending   0     1s
--
web-0   1/1   Running   0     12s
web-1   1/1   Running   0     7s
web-2   1/1   Running   0     3s
```

`web-1` n'est créé que lorsque `web-0` est **prêt**, `web-2` que lorsque `web-1` l'est. (Pour des pods indépendants, `podManagementPolicy: Parallel` les crée tous ensemble, en gardant les noms et les volumes stables.)

```bash
kubectl -n ch7 get pods,pvc -l app=web -o wide
```

```
NAME        READY   STATUS    RESTARTS   AGE   IP            NODE    NOMINATED NODE   READINESS GATES
pod/web-0   1/1     Running   0          18s   10.42.2.107   node2   <none>           <none>
pod/web-1   1/1     Running   0          13s   10.42.1.116   node1   <none>           <none>
pod/web-2   1/1     Running   0          9s    10.42.0.120   cp1     <none>           <none>

NAME                              STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE   VOLUMEMODE
persistentvolumeclaim/www-web-0   Bound    pvc-1a5c4b1c-7402-4684-a125-3289dca544ff   50Mi       RWO            local-path     <unset>                 18s   Filesystem
persistentvolumeclaim/www-web-1   Bound    pvc-5a4c9c94-eef8-40f3-b177-4e75717956bc   50Mi       RWO            local-path     <unset>                 13s   Filesystem
persistentvolumeclaim/www-web-2   Bound    pvc-0f89f432-bc44-40a6-a5fb-72d694c2ef14   50Mi       RWO            local-path     <unset>                 9s    Filesystem
```

Chaque pod a **sa** PVC, nommée `<modèle>-<pod>` : `www-web-0`, `www-web-1`, `www-web-2`. Les PVC portent les labels du modèle de pod, d'où le `-l app=web` commun.

**Un nom DNS par pod**

Écrivons dans chaque volume le nom du pod, puis interrogeons le DNS depuis un pod client :

```bash
for i in 0 1 2; do
  kubectl -n ch7 exec web-$i -- sh -c 'echo "je suis $(hostname)" > /usr/share/nginx/html/index.html'
done
kubectl -n ch7 exec client -- nslookup web.ch7.svc.cluster.local
kubectl -n ch7 exec client -- nslookup web-1.web.ch7.svc.cluster.local
kubectl -n ch7 exec client -- wget -qO- web-1.web
```

```
Name:	web.ch7.svc.cluster.local
Address: 10.42.2.107
Name:	web.ch7.svc.cluster.local
Address: 10.42.1.116
Name:	web.ch7.svc.cluster.local
Address: 10.42.0.120

Name:	web-1.web.ch7.svc.cluster.local
Address: 10.42.1.116
je suis web-1
```

Le Service *headless* renvoie l'adresse de **chaque** pod (chapitre 6), et chaque pod reçoit son propre nom : **`<pod>.<service>.<namespace>.svc.cluster.local`** (ou `web-1.web` depuis le même namespace). C'est ce qui permet à une réplique de base de données de joindre « le primaire » `pg-0.pg`, et pas n'importe quelle instance.

> 💡 Le `nslookup` de busybox (images alpine) gère mal les noms courts quand il affiche les tentatives du domaine de recherche : utilisez le nom complet pour `nslookup`. `wget`, `curl` ou l'application, eux, résolvent sans problème `web-1.web`.

**Identité conservée, IP perdue**

```bash
kubectl -n ch7 get pod web-1 -o wide
kubectl -n ch7 delete pod web-1
kubectl -n ch7 wait --for=condition=Ready pod/web-1 --timeout=60s
kubectl -n ch7 get pod web-1 -o wide
kubectl -n ch7 exec client -- wget -qO- web-1.web
```

```
NAME    READY   STATUS    RESTARTS   AGE   IP            NODE    NOMINATED NODE   READINESS GATES
web-1   1/1     Running   0          30s   10.42.1.116   node1   <none>           <none>
pod "web-1" deleted from ch7 namespace
pod/web-1 condition met
NAME    READY   STATUS    RESTARTS   AGE   IP            NODE    NOMINATED NODE   READINESS GATES
web-1   1/1     Running   0          3s    10.42.1.117   node1   <none>           <none>
je suis web-1
```

Le pod recréé porte le **même nom**, revient sur le **même nœud** (son PV `local-path` y est attaché) et retrouve **ses données** ; seule son **IP** change. Les clients doivent donc toujours passer par le **nom**.

> ⚠️ Juste après la recréation, un client peut encore obtenir l'**ancienne IP** pendant quelques secondes : CoreDNS garde ses réponses en cache (`cache 30` dans la configuration de k3s). Lors de nos essais, une requête deux secondes après la recréation de `web-1` a échoué (`download timed out`), la suivante a réussi. Une application doit savoir **réessayer** et **résoudre à nouveau** le nom.

**Les PVC survivent au StatefulSet**

```bash
kubectl -n ch7 delete sts web
kubectl -n ch7 get pods -l app=web
kubectl -n ch7 get pvc
kubectl -n ch7 apply -f sts-web.yaml
kubectl -n ch7 rollout status sts/web --timeout=120s
kubectl -n ch7 exec client -- wget -qO- web-2.web
```

```
statefulset.apps "web" deleted from ch7 namespace
No resources found in ch7 namespace.
NAME        STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
www-web-0   Bound    pvc-1a5c4b1c-7402-4684-a125-3289dca544ff   50Mi       RWO            local-path     <unset>                 80s
www-web-1   Bound    pvc-5a4c9c94-eef8-40f3-b177-4e75717956bc   50Mi       RWO            local-path     <unset>                 75s
www-web-2   Bound    pvc-0f89f432-bc44-40a6-a5fb-72d694c2ef14   50Mi       RWO            local-path     <unset>                 71s
service/web unchanged
statefulset.apps/web created
partitioned roll out complete: 3 new pods have been updated...
je suis web-2
```

Supprimer le StatefulSet (ou le réduire à moins de répliques) **ne supprime pas** les PVC : Kubernetes protège les données par défaut. Le StatefulSet recréé retrouve chaque PVC par son nom. Pour nettoyer, il faut supprimer les PVC **explicitement** (`kubectl delete pvc -l app=web`).

Ce comportement se règle avec `persistentVolumeClaimRetentionPolicy` :

```yaml
spec:
  persistentVolumeClaimRetentionPolicy:
    whenDeleted: Retain     # Retain (défaut) ou Delete : à la suppression du StatefulSet
    whenScaled: Retain      # Retain (défaut) ou Delete : à la réduction du nombre de répliques
```

Avec `whenDeleted: Delete`, nous avons vérifié que `kubectl delete sts web` supprime aussi les trois PVC, leurs PV et les dossiers sur les nœuds.

> 📌 Un StatefulSet fournit l'**identité** et le **stockage**, pas la **réplication des données** : trois pods PostgreSQL dans un StatefulSet sont trois bases **indépendantes** et vides. Faire de `pg-1` une réplique de `pg-0` est le travail de PostgreSQL lui-même (ou d'un opérateur, voir plus bas).

---

### 7.3.2. Une base PostgreSQL dans Kubernetes

Rassemblons tout : un **Secret** pour les identifiants, un **Service *headless*** pour le nom DNS, un **StatefulSet** à une réplique avec `volumeClaimTemplates`, et des **sondes** `pg_isready` (étudiées au chapitre 8).

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: pg-creds
type: Opaque
stringData:
  POSTGRES_USER: boutique
  POSTGRES_DB: boutique
  POSTGRES_PASSWORD: Mdp-Postgres-2026
---
apiVersion: v1
kind: Service
metadata:
  name: pg
spec:
  clusterIP: None
  selector:
    app: pg
  ports:
    - port: 5432
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: pg
spec:
  serviceName: pg
  replicas: 1
  selector:
    matchLabels:
      app: pg
  template:
    metadata:
      labels:
        app: pg
    spec:
      containers:
        - name: postgres
          image: docker.io/library/postgres:17-alpine
          env:
            - name: POSTGRES_USER                         # non sensible : variable
              valueFrom:
                secretKeyRef: { name: pg-creds, key: POSTGRES_USER }
            - name: POSTGRES_DB
              valueFrom:
                secretKeyRef: { name: pg-creds, key: POSTGRES_DB }
            - name: POSTGRES_PASSWORD_FILE                # sensible : fichier
              value: /run/secrets/pg/POSTGRES_PASSWORD
          ports:
            - containerPort: 5432
          volumeMounts:
            - name: data
              mountPath: /var/lib/postgresql/data
            - name: creds
              mountPath: /run/secrets/pg
              readOnly: true
          readinessProbe:                                 # prêt = accepte les connexions
            exec:
              command: ["pg_isready", "-U", "boutique", "-d", "boutique"]
            periodSeconds: 5
          livenessProbe:                                  # vivant, sinon redémarré
            exec:
              command: ["pg_isready", "-U", "boutique", "-d", "boutique"]
            initialDelaySeconds: 30
            periodSeconds: 10
      volumes:
        - name: creds
          secret:
            secretName: pg-creds
            items:                                        # ne monter que le mot de passe
              - key: POSTGRES_PASSWORD
                path: POSTGRES_PASSWORD
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 1Gi
```

```bash
kubectl -n ch7 apply -f postgres.yaml
kubectl -n ch7 rollout status sts/pg --timeout=120s
kubectl -n ch7 get pods,pvc -o wide
kubectl -n ch7 exec pg-0 -- env | grep POSTGRES
```

```
secret/pg-creds created
service/pg created
statefulset.apps/pg created
Waiting for 1 pods to be ready...
partitioned roll out complete: 1 new pods have been updated...
NAME       READY   STATUS    RESTARTS   AGE   IP           NODE   NOMINATED NODE   READINESS GATES
pod/pg-0   1/1     Running   0          5s    10.42.0.66   cp1    <none>           <none>

NAME                              STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE   VOLUMEMODE
persistentvolumeclaim/data-pg-0   Bound    pvc-c4736e13-ecfc-4a24-9ee4-f6907cb0e149   1Gi        RWO            local-path     <unset>                 5s    Filesystem
POSTGRES_PASSWORD_FILE=/run/secrets/pg/POSTGRES_PASSWORD
POSTGRES_USER=boutique
POSTGRES_DB=boutique
```

Le mot de passe n'apparaît **pas** dans l'environnement : seul le **chemin** du fichier y est.

**Les données survivent au pod**

```bash
kubectl -n ch7 exec pg-0 -- psql -U boutique -d boutique -c 'CREATE TABLE notes(texte text);' -c "INSERT INTO notes VALUES ('survit au pod');"
kubectl -n ch7 delete pod pg-0
kubectl -n ch7 wait --for=condition=Ready pod/pg-0 --timeout=90s
kubectl -n ch7 exec pg-0 -- psql -U boutique -d boutique -c 'SELECT * FROM notes;'
```

```
CREATE TABLE
INSERT 0 1
pod "pg-0" deleted from ch7 namespace
pod/pg-0 condition met
     texte     
---------------
 survit au pod
(1 row)
```

**Se connecter par le réseau**

Un client (l'API de la boutique, par exemple) se connecte par le nom `pg` (Service *headless*, qui renvoie l'IP de l'unique pod) ou `pg-0.pg` ; il doit alors fournir le mot de passe :

```bash
kubectl -n ch7 exec pg-0 -- sh -c 'PGPASSWORD=$(cat /run/secrets/pg/POSTGRES_PASSWORD) psql -h pg-0.pg.ch7.svc.cluster.local -U boutique -d boutique -tc "SELECT count(*) FROM notes"'
```

```
     1
```

> 📌 `psql` **sans** `-h`, à l'intérieur du pod, passe par le socket Unix local, que l'image PostgreSQL accepte sans mot de passe (`trust`). Par le réseau, le mot de passe est exigé (`scram-sha-256`).

**Changer le mot de passe dans le Secret… ne change rien**

```bash
kubectl -n ch7 patch secret pg-creds -p '{"stringData":{"POSTGRES_PASSWORD":"Nouveau-Mdp-2027"}}'
kubectl -n ch7 delete pod pg-0
kubectl -n ch7 wait --for=condition=Ready pod/pg-0 --timeout=90s
kubectl -n ch7 exec pg-0 -- cat /run/secrets/pg/POSTGRES_PASSWORD; echo
kubectl -n ch7 exec pg-0 -- sh -c 'PGPASSWORD=$(cat /run/secrets/pg/POSTGRES_PASSWORD) psql -h pg-0.pg -U boutique -d boutique -tc "SELECT 1"'
kubectl -n ch7 logs pg-0 | grep -i skipping
```

```
secret/pg-creds patched
pod "pg-0" deleted from ch7 namespace
pod/pg-0 condition met
Nouveau-Mdp-2027
psql: error: connection to server at "pg-0.pg" (10.42.0.71), port 5432 failed: FATAL:  password authentication failed for user "boutique"
command terminated with exit code 2
PostgreSQL Database directory appears to contain a database; Skipping initialization
```

Les variables `POSTGRES_*` ne servent qu'à **initialiser** un dossier de données **vide**. Au redémarrage, la base existe déjà (`Skipping initialization`) : le mot de passe en base reste l'ancien. Pour le changer, on le modifie **d'abord dans PostgreSQL** (`ALTER USER boutique PASSWORD '…'`), **puis** dans le Secret, puis on redémarre les clients.

> ⚠️ Le même piège existe avec Podman et Docker (volume déjà initialisé). Il explique beaucoup d'erreurs « password authentication failed » après un `kubectl apply` d'un Secret modifié : la base a gardé l'ancien mot de passe, et le volume a survécu.

**Une base dans Kubernetes : jusqu'où ?**

Ce StatefulSet convient pour un labo, un environnement de développement ou une petite application. Pour une base de **production**, il manque beaucoup de choses : réplication et bascule automatique, sauvegardes et restauration à un instant donné, mises à jour de version majeure, supervision. Deux voies :

- une base **managée** hors du cluster (offre du fournisseur cloud), que les pods joignent comme un service externe ;
- un **opérateur**, programme qui tourne dans le cluster et pilote PostgreSQL à partir d'un objet de haut niveau (« je veux un cluster PostgreSQL de 3 instances, sauvegardé chaque nuit »). **CloudNativePG** est l'opérateur de référence pour PostgreSQL : nous le verrons au chapitre 11.

---

## Résumé

| Notion | À retenir |
|---|---|
| ConfigMap | Configuration non sensible ; `env`/`envFrom` (figé) ou volume (mis à jour en ~1 min) ; `subPath` jamais mis à jour |
| Mise à jour | L'application doit relire : en pratique `kubectl rollout restart` |
| Secret | Comme une ConfigMap, pour le sensible ; base64 = **encodage**, pas chiffrement |
| `stringData` | Écrire en clair ; attention à l'annotation `last-applied-configuration` de `kubectl apply` |
| Secret en fichier | tmpfs, lecture seule, `defaultMode` ; préférer les variables `*_FILE` |
| Protection | RBAC (qui lit les Secrets), chiffrement au repos (`--secrets-encryption` dans k3s), gestionnaire externe |
| `emptyDir` | Vide, partagé dans le pod, supprimé avec lui |
| `hostPath` | Dossier du nœud : lié au nœud, dangereux, réservé aux composants système |
| PVC / PV | Le besoin (namespace) / le disque réel (cluster), liés un à un |
| Modes d'accès | RWO (un nœud), RWOP (un pod), ROX, RWX (stockage réseau) |
| `reclaimPolicy` | `Delete` (défaut des classes : données supprimées avec la PVC) ou `Retain` |
| StorageClass | Provisionnement dynamique ; `local-path` par défaut dans k3s |
| `local-path` | Dossier `/var/lib/rancher/k3s/storage/` du nœud, `WaitForFirstConsumer`, pod lié au nœud, pas de quota |
| NFS | Partage réseau en RWX : PV `nfs:` (statique) ou pilote CSI NFS (dynamique) ; client NFS sur chaque nœud ; `root_squash` → droits du dossier (`mountPermissions`) ; pas pour une base |
| StatefulSet | Noms ordinaux, démarrage ordonné, une PVC par pod, DNS `pod.service` |
| PVC d'un StatefulSet | Conservées à la suppression (`persistentVolumeClaimRetentionPolicy`) |
| PostgreSQL | StatefulSet + Secret (`POSTGRES_PASSWORD_FILE`) + headless + sondes ; `POSTGRES_*` seulement à l'initialisation |

---

## Glossaire

| Terme | Définition |
|---|---|
| **ConfigMap** | Objet qui stocke de la configuration non sensible sous forme de clés et de valeurs |
| **Secret** | Objet qui stocke des données sensibles, encodées en base64 |
| **`stringData`** | Champ d'un Secret qui accepte des valeurs en clair, encodées par l'API |
| **`subPath`** | Montage d'un seul élément d'un volume, à un chemin précis |
| **`imagePullSecrets`** | Référence à un Secret d'identifiants de registre, pour tirer une image privée |
| **Chiffrement au repos** | Chiffrement des Secrets avant leur écriture dans la base du cluster |
| **`emptyDir`** | Volume vide créé avec le pod et détruit avec lui |
| **`hostPath`** | Volume qui monte un dossier du nœud dans le conteneur |
| **PersistentVolume (PV)** | Ressource de stockage du cluster, liée à un disque réel |
| **PersistentVolumeClaim (PVC)** | Demande de stockage d'une application, liée à un PV |
| **Mode d'accès** | Manière dont un volume peut être monté : RWO, RWOP, ROX, RWX |
| **`reclaimPolicy`** | Sort d'un PV quand sa PVC est supprimée : `Delete` ou `Retain` |
| **StorageClass** | Description d'un type de stockage et de son provisionneur |
| **Provisionnement dynamique** | Création automatique d'un PV pour répondre à une PVC |
| **CSI** | *Container Storage Interface* : interface standard des pilotes de stockage |
| **NFS** | *Network File System* : partage de fichiers par le réseau, accessible de plusieurs nœuds à la fois (RWX) |
| **`root_squash`** | Option d'un export NFS (par défaut) : le root d'un client est traité comme `nobody` sur le serveur |
| **`WaitForFirstConsumer`** | Mode qui retarde la création du volume jusqu'au placement du premier pod |
| **StatefulSet** | Contrôleur de pods à identité stable (nom, DNS, volume) |
| **`volumeClaimTemplates`** | Modèle de PVC d'un StatefulSet : une PVC créée par pod |
| **Opérateur** | Programme qui pilote une application complexe à partir d'objets Kubernetes de haut niveau |

---

## Travaux pratiques

> Sur **`cp1`**, en tant que `vagrant`, dans le namespace **`tp7`** (`kubectl create namespace tp7`, puis `kubectl config set-context --current --namespace=tp7`). Solutions : [Exercices/07_ConfigurationEtStockage.md](Exercices/07_ConfigurationEtStockage.md).

### TP 1 — ConfigMap et Secret (TP 7.1)

On veut servir une page nginx dont le **contenu** et la **configuration** viennent du cluster, protégée par un mot de passe.

1. Dans `~/tp7`, écrivez trois fichiers : `index.html` (une page de votre choix), `prive.html` (une autre page) et `default.conf`, une configuration nginx qui écoute sur le port 80, sert `/usr/share/nginx/html` et protège `/prive/` par une authentification HTTP (`auth_basic` et `auth_basic_user_file /etc/nginx/secrets/htpasswd`). Créez une ConfigMap `site` contenant les trois fichiers.
2. Créez un Secret `htpasswd` contenant la clé `htpasswd` : une ligne `formation:<mot de passe haché>`. Indice : `openssl passwd -apr1 <mot de passe>` produit le hachage.
3. Écrivez `~/tp7/site.yaml` : un Deployment `site` (`nginx:1.28-alpine`) qui monte la ConfigMap pour que `index.html` soit servi sur `/` et `prive.html` sur `/prive/` (indice : `items`), `default.conf` dans `/etc/nginx/conf.d/` **sans écraser le reste de `/etc/nginx`**, et le Secret dans `/etc/nginx/secrets/` en lecture seule. Exposez-le par un Service `NodePort` sur le port **30707** et testez `/` et `/prive/`, sans mot de passe, avec le bon, avec un faux.
4. Modifiez `index.html` dans la ConfigMap. Combien de temps avant que la page change ? Modifiez maintenant `default.conf` (par exemple, ajoutez un en-tête `add_header X-Formation tp7;`) : l'en-tête apparaît-il ? Pourquoi ? Comment l'obtenir ?
5. Retrouvez le mot de passe haché à partir du Secret, avec `kubectl` seulement. Qu'en concluez-vous sur la protection d'un Secret ? Quelles sont les deux mesures qui la renforcent ?

### TP 2 — PostgreSQL en StatefulSet (TP 7.2)

1. Créez un Secret `pg` (utilisateur `app`, base `app`, mot de passe de votre choix) **sans** écrire le mot de passe dans un fichier YAML.
2. Écrivez `~/tp7/pg.yaml` : un Service *headless* `pg` et un StatefulSet `pg` (1 réplique, `postgres:17-alpine`), avec `POSTGRES_PASSWORD_FILE`, une sonde `pg_isready` et un `volumeClaimTemplates` de 1 Gi. Appliquez-le. Sur quel nœud tourne `pg-0` ? Où sont ses données sur ce nœud ?
3. Créez une table et insérez une ligne. Supprimez le pod : les données sont-elles toujours là ? Sur quel nœud est-il revenu ? Pourquoi ?
4. Depuis un pod client (`postgres:17-alpine`, `sleep infinity`), connectez-vous à la base par `pg-0.pg`, puis par `pg`, en fournissant le mot de passe.
5. Supprimez le StatefulSet, puis réappliquez-le. Que sont devenues la PVC et les données ?
6. Passez le StatefulSet à 2 répliques. Le pod `pg-1` contient-il la table ? Que renvoie maintenant le nom `pg` ? Expliquez.
7. Supprimez le **namespace** `tp7` : que deviennent les PVC, les PV et les dossiers sur les nœuds ?

### Exercice d'application

> **[Boutique, saison 4](exercices/07_ConfigurationEtStockage/boutique/README.md)** : la boutique du chapitre 6 avec ses identifiants dans un **Secret**, sa configuration dans une **ConfigMap**, et sa base PostgreSQL en **StatefulSet** avec un volume persistant. Persistance des données, PVC qui survit, mise à jour de la configuration. Corrigé : [exercices/solutions/07_ConfigurationEtStockage/boutique/](exercices/solutions/07_ConfigurationEtStockage/boutique/README.md).

---

➡️ **Chapitre suivant** : [8. Exploitation et cycle de vie](08_ExploitationEtCycleDeVie.md)
