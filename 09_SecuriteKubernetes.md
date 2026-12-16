# Chapitre 9 — Sécurité Kubernetes

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - distinguer **utilisateurs** et **ServiceAccounts**, et ne donner un jeton d'API qu'aux pods qui en ont besoin ;
> - accorder des droits **au plus juste** avec le **RBAC** (Role, ClusterRole, RoleBinding) et les **vérifier** avec `kubectl auth can-i` ;
> - durcir un conteneur avec le **`securityContext`** : non root, système de fichiers en lecture seule, sans capabilities, seccomp ;
> - imposer ce durcissement à tout un namespace avec **Pod Security Admission** (*baseline*, *restricted*) ;
> - cloisonner le réseau des pods avec des **NetworkPolicies** ;
> - situer les questions de **chaîne d'approvisionnement** : provenance et scan des images, chiffrement et gestion externe des Secrets.

> 💡 Prérequis : chapitres 2 (rootless, capabilities, seccomp), 6 à 8. Ce chapitre est nouveau par rapport à la formation Docker avancée ; il prolonge son chapitre 8 (sécurité des conteneurs). Les commandes se lancent sur **`cp1`**, dans le namespace `ch9` (`kubectl create namespace ch9`). Les manifestes des exemples sont dans `~/demos/09/`.

---

## Sommaire

- [Défendre en profondeur](#défendre-en-profondeur)
- [9.1. Contrôle d'accès](#91-contrôle-daccès)
  - [9.1.1. Authentification, ServiceAccounts](#911-authentification-serviceaccounts)
  - [9.1.2. RBAC : Roles, ClusterRoles, Bindings](#912-rbac--roles-clusterroles-bindings)
- [9.2. Sécurité des pods](#92-sécurité-des-pods)
  - [9.2.1. `securityContext`](#921-securitycontext)
  - [9.2.2. Pod Security Admission](#922-pod-security-admission-privileged-baseline-restricted)
- [9.3. Réseau](#93-réseau)
  - [9.3.1. NetworkPolicies](#931-networkpolicies)
- [9.4. Chaîne d'approvisionnement](#94-chaîne-dapprovisionnement)
  - [9.4.1. Images : provenance, scan, registres autorisés](#941-images--provenance-scan-registres-autorisés)
  - [9.4.2. Secrets au repos et gestion externe des secrets](#942-secrets-au-repos-et-gestion-externe-des-secrets)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Défendre en profondeur

Un cluster accueille plusieurs applications, plusieurs équipes, et il est piloté par une API accessible sur le réseau. La sécurité y repose sur plusieurs **barrières indépendantes** : si l'une cède, les autres limitent les dégâts.

```
  Qui peut parler à l'API ?        Que peut faire un conteneur ?      Qui peut joindre qui ?
  ┌───────────────────────┐        ┌───────────────────────────┐      ┌──────────────────────┐
  │ Authentification      │        │ securityContext           │      │ NetworkPolicies      │
  │ (certificat, jeton)   │        │ (non root, lecture seule, │      │ (flux autorisés      │
  │ RBAC (droits)         │        │  capabilities, seccomp)   │      │  entre pods)         │
  │          9.1          │        │ Pod Security Admission    │      │          9.3         │
  └───────────────────────┘        │          9.2              │      └──────────────────────┘
                                   └───────────────────────────┘
                 Que contient l'image ? D'où vient-elle ? Où sont les secrets ?  (9.4)
```

Beaucoup de ces barrières existent déjà avec Podman (chapitre 2) ; Kubernetes en ajoute qui sont propres au cluster :

| Barrière | Avec Podman | Avec Kubernetes |
|---|---|---|
| Qui pilote les conteneurs ? | Tout utilisateur qui a un compte sur la machine (rootless : ses propres conteneurs) | Les identités **authentifiées** auprès de l'API, selon leurs droits **RBAC** |
| Utilisateur du conteneur | `--user`, `--userns=auto`, rootless | `securityContext.runAsUser`, `runAsNonRoot` |
| Capabilities | 11 par défaut, `--cap-drop all` | **14** par défaut, `capabilities.drop: ["ALL"]` |
| seccomp | Profil par défaut **toujours** appliqué | **Aucun** par défaut ; `seccompProfile: RuntimeDefault` à demander |
| Lecture seule | `--read-only` | `readOnlyRootFilesystem: true` |
| Imposer des règles à tous | — | **Pod Security Admission** par namespace |
| Cloisonnement réseau | Réseaux Podman séparés | **NetworkPolicies** (au sein d'un même réseau de pods) |

> ⚠️ Kubernetes est **permissif par défaut** : un pod sans réglage tourne avec l'utilisateur de l'image (souvent root), 14 capabilities, sans seccomp, avec un jeton d'accès à l'API, et peut joindre tous les autres pods du cluster. Tout ce chapitre consiste à **resserrer** ces valeurs par défaut.

---

## 9.1. Contrôle d'accès

Chaque requête à l'API server passe trois étapes :

```
 requête ──► 1. Authentification ──► 2. Autorisation (RBAC) ──► 3. Admission ──► enregistrée
             « qui êtes-vous ? »     « avez-vous le droit ? »   « la demande est-elle
                                                                 conforme ? » (PSA, 9.2.2)
```

### 9.1.1. Authentification, ServiceAccounts

Kubernetes distingue deux sortes d'identités :

| | Utilisateurs (humains) | ServiceAccounts (programmes) |
|---|---|---|
| Objet Kubernetes ? | **Non** : Kubernetes ne stocke aucun utilisateur | **Oui** : `kubectl create serviceaccount` |
| Portée | Cluster | Un **namespace** |
| Preuve d'identité | Certificat client signé par l'autorité du cluster, ou fournisseur d'identité de l'entreprise (OIDC : Keycloak, Entra ID…) | **Jeton** (JWT) signé par le cluster, à durée limitée |
| Nom vu par le RBAC | Celui du certificat (`CN`) ou du jeton OIDC | `system:serviceaccount:<namespace>:<nom>` |

Le kubeconfig du labo est un certificat client du groupe `system:masters` (chapitre 5) : un **super-administrateur** que rien ne limite. En entreprise, chacun reçoit sa propre identité, avec ses droits.

**ServiceAccounts.** Chaque namespace a un ServiceAccount `default`, attribué à tout pod qui n'en précise pas. Kubernetes **monte** dans chaque conteneur un jeton de ce compte :

```bash
kubectl -n ch9 create deployment web --image=nginx:1.28-alpine
kubectl -n ch9 exec deploy/web -- ls /var/run/secrets/kubernetes.io/serviceaccount
```

```
ca.crt
namespace
token
```

Avec ce jeton, le processus du conteneur peut appeler l'API avec les droits du compte. Le compte `default` n'a aucun droit (sauf ceux qu'on lui aurait donnés par erreur). Mais un serveur web ou une base de données n'ont **aucune** raison de parler à l'API : le jeton est un risque inutile si l'application est compromise.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: web
  namespace: ch9
automountServiceAccountToken: false     # pour tous les pods qui utilisent ce compte
---
# … ou dans le pod lui-même
spec:
  serviceAccountName: web
  automountServiceAccountToken: false
```

| Bonne pratique | Pourquoi |
|---|---|
| Un ServiceAccount **par application** | Des droits propres à chacune, visibles dans le RBAC |
| `automountServiceAccountToken: false` sauf besoin | Pas de jeton à voler si l'application n'appelle pas l'API |
| Ne jamais donner de droits au compte `default` | Tous les pods du namespace en hériteraient |

**Un jeton pour un outil externe.** Une chaîne de déploiement, un tableau de bord ou un collègue en lecture seule peuvent utiliser un ServiceAccount. `kubectl create token` délivre un jeton **à durée limitée** (1 h par défaut), à placer dans un kubeconfig dédié :

```bash
kubectl -n ch9 create serviceaccount lecteur
kubectl config set-credentials lecteur --kubeconfig=lecteur.kubeconfig \
  --token="$(kubectl -n ch9 create token lecteur --duration=1h)"
# + set-cluster et set-context : voir TP 1
KUBECONFIG=lecteur.kubeconfig kubectl auth whoami
```

```
ATTRIBUTE                                           VALUE
Username                                            system:serviceaccount:ch9:lecteur
Groups                                              [system:serviceaccounts system:serviceaccounts:ch9 system:authenticated]
```

> ⚠️ Un jeton est un **mot de passe** : il ne s'affiche pas, ne se colle pas dans un ticket, ne se versionne pas dans Git. La substitution `"$(kubectl create token …)"` le passe directement au fichier sans l'afficher. Préférez des jetons **courts** (`--duration`) ; à son expiration, on en demande un nouveau.

### 9.1.2. RBAC : Roles, ClusterRoles, Bindings

Le **RBAC** (*Role-Based Access Control*) répond à la question « qui peut faire quoi, sur quoi, où ? ». Il est **additif** : tout est interdit, sauf ce qu'une règle autorise. Il n'existe pas de règle d'interdiction.

Quatre objets :

| Objet | Contenu | Portée |
|---|---|---|
| **Role** | Une liste de **règles** (verbes × ressources) | Un namespace |
| **ClusterRole** | Une liste de règles | Tout le cluster (ou réutilisable dans chaque namespace) |
| **RoleBinding** | Attribue un Role **ou** un ClusterRole à des sujets (utilisateurs, groupes, ServiceAccounts) | **Un** namespace |
| **ClusterRoleBinding** | Attribue un ClusterRole à des sujets | **Tout** le cluster |

```
   ┌───────────────┐   « qui »   ┌──────────────┐   « quoi »   ┌──────────────────────────┐
   │ ServiceAccount│◄────────────│ RoleBinding  │─────────────►│ Role ou ClusterRole      │
   │ ch9/lecteur   │  subjects   │ (namespace   │   roleRef    │ get, list, watch sur     │
   └───────────────┘             │  ch9)        │              │ pods, services, …        │
                                 └──────────────┘              └──────────────────────────┘
            Le binding décide du « où » : un RoleBinding limite au namespace ch9
```

**Les verbes** correspondent aux opérations de l'API :

| Verbe | Commandes `kubectl` concernées |
|---|---|
| `get`, `list`, `watch` | `get`, `describe`, `get -w` |
| `create` | `create`, `apply` (nouvel objet), `run` |
| `update`, `patch` | `apply` (objet existant), `edit`, `scale`, `set image`, `label` |
| `delete`, `deletecollection` | `delete` |
| Sous-ressources | `pods/log` (journaux), `pods/exec` (`exec`), `pods/portforward`, `deployments/scale` |

**Les ClusterRoles prédéfinis** couvrent la plupart des besoins ; on les attribue **par namespace** avec un RoleBinding :

| ClusterRole | Droits |
|---|---|
| `view` | Lire presque tout (pods, journaux, Deployments, Services, ConfigMaps…), **sauf les Secrets** |
| `edit` | `view` + créer, modifier et supprimer les objets applicatifs, Secrets compris ; pas le RBAC |
| `admin` | `edit` + gérer le RBAC **du namespace** (Roles, RoleBindings) |
| `cluster-admin` | Tout, partout. À réserver aux administrateurs du cluster |

**Un compte en lecture seule** sur le namespace `ch9` :

```bash
kubectl -n ch9 create rolebinding lecteur-view --clusterrole=view --serviceaccount=ch9:lecteur
```

On **vérifie** les droits avec `kubectl auth can-i`. En tant qu'administrateur, `--as` pose la question pour quelqu'un d'autre :

```bash
A=system:serviceaccount:ch9:lecteur
kubectl auth can-i list pods     -n ch9     --as=$A
kubectl auth can-i get pods/log  -n ch9     --as=$A
kubectl auth can-i delete pods   -n ch9     --as=$A
kubectl auth can-i get secrets   -n ch9     --as=$A
kubectl auth can-i create pods/exec -n ch9  --as=$A
kubectl auth can-i list pods     -n default --as=$A
```

```
yes
yes
no
no
no
no
```

Et à l'usage, avec son propre kubeconfig, le lecteur reçoit des refus explicites :

```bash
export KUBECONFIG=lecteur.kubeconfig
kubectl get pods
kubectl delete deployment web
kubectl get secrets
kubectl scale deployment web --replicas=2
kubectl exec deploy/web -- id
```

```
NAME                   READY   STATUS    RESTARTS   AGE
web-64fc786fb9-m7kcb   1/1     Running   0          67s
Error from server (Forbidden): deployments.apps "web" is forbidden: User "system:serviceaccount:ch9:lecteur" cannot delete resource "deployments" in API group "apps" in the namespace "ch9"
Error from server (Forbidden): secrets is forbidden: User "system:serviceaccount:ch9:lecteur" cannot list resource "secrets" in API group "" in the namespace "ch9"
Error from server (Forbidden): deployments.apps "web" is forbidden: User "system:serviceaccount:ch9:lecteur" cannot patch resource "deployments/scale" in API group "apps" in the namespace "ch9"
error: unable to upgrade connection: pods "web-64fc786fb9-m7kcb" is forbidden: User "system:serviceaccount:ch9:lecteur" cannot create resource "pods/exec" in API group "" in the namespace "ch9"
```

Le message dit tout : **qui** (`User`), quel **verbe**, quelle **ressource**, quel **groupe d'API**, quel **namespace**. C'est exactement la règle qu'il faudrait ajouter, si ce droit était légitime.

`kubectl auth can-i --list` donne la liste complète des droits d'une identité (extrait) :

```bash
kubectl auth can-i --list -n ch9 --as=system:serviceaccount:ch9:lecteur
```

```
Resources                                       Non-Resource URLs   Resource Names   Verbs
configmaps                                      []                  []               [get list watch]
events                                          []                  []               [get list watch]
pods/log                                        []                  []               [get list watch]
pods                                            []                  []               [get list watch]
services                                        []                  []               [get list watch]
…
```

**Un rôle sur mesure.** Une chaîne de déploiement doit modifier l'image des Deployments et lire les pods et leurs journaux, mais rien supprimer (`~/demos/09/deployeur.yaml`) :

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: deployeur
  namespace: ch9
rules:
- apiGroups: ["apps"]                     # groupe d'API (« "" » = groupe de base : pods, services…)
  resources: ["deployments"]
  verbs: ["get", "list", "watch", "update", "patch"]
- apiGroups: [""]
  resources: ["pods", "pods/log"]
  verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: deployeur
  namespace: ch9
subjects:
- kind: ServiceAccount
  name: deployeur
  namespace: ch9
roleRef:
  kind: Role
  name: deployeur
  apiGroup: rbac.authorization.k8s.io
```

```bash
A=system:serviceaccount:ch9:deployeur
kubectl -n ch9 set image deployment/web nginx=nginx:1.29-alpine --as=$A
kubectl -n ch9 delete deployment web --as=$A
```

```
deployment.apps/web image updated
Error from server (Forbidden): deployments.apps "web" is forbidden: User "system:serviceaccount:ch9:deployeur" cannot delete resource "deployments" in API group "apps" in the namespace "ch9"
```

> 💡 Le groupe d'API d'une ressource se lit dans `kubectl api-resources` (colonne `APIVERSION` : `apps/v1` → groupe `apps` ; `v1` → groupe vide `""`). Une erreur fréquente est de mettre `deployments` dans le groupe `""` : la règle ne correspond alors à rien.

Les règles du **moindre privilège** :

| Règle | Pourquoi |
|---|---|
| RoleBinding plutôt que ClusterRoleBinding | Les droits s'arrêtent au namespace |
| Partir de `view` / `edit`, ou d'un Role sur mesure | Plutôt que `cluster-admin` « pour que ça marche » |
| Lister les verbes et les ressources explicitement | Le joker `*` donne aussi les ressources ajoutées plus tard |
| Traiter `secrets`, `pods/exec` et la création de pods comme des droits **sensibles** | Ils donnent accès aux données et aux identités des applications du namespace |
| Vérifier avec `auth can-i` après chaque changement | Un oubli ou un excès se voient immédiatement |

> 📌 **À retenir** : RBAC = qui (sujets) × quoi (verbes sur des ressources) × où (namespace du binding). Additif, sans interdiction. `kubectl auth can-i` répond par `yes` / `no`, et les erreurs `Forbidden` nomment la règle manquante.

---

## 9.2. Sécurité des pods

### 9.2.1. `securityContext`

Le `securityContext` reprend, dans le manifeste, les leviers de durcissement vus avec Podman au chapitre 2. Il se place au niveau du **pod** (valable pour tous ses conteneurs) ou du **conteneur** (prioritaire) :

| Champ | Niveau | Effet | Équivalent Podman |
|---|---|---|---|
| `runAsUser`, `runAsGroup` | pod, conteneur | UID / GID du processus | `--user 101:101` |
| `runAsNonRoot: true` | pod, conteneur | **Refuse de démarrer** si l'utilisateur effectif est root (UID 0) | — |
| `fsGroup` | pod | Groupe propriétaire des volumes montés | `:U` (approché) |
| `readOnlyRootFilesystem: true` | conteneur | Système de fichiers de l'image en lecture seule | `--read-only` |
| `allowPrivilegeEscalation: false` | conteneur | Un processus ne peut pas gagner de droits (setuid, `sudo`) | `--security-opt no-new-privileges` |
| `capabilities: { drop: ["ALL"] }` | conteneur | Retire toutes les capabilities | `--cap-drop all` |
| `seccompProfile: { type: RuntimeDefault }` | pod, conteneur | Filtre d'appels système du runtime | Appliqué par défaut |

**Un nginx durci** (`~/demos/09/durci.yaml`). L'image `nginxinc/nginx-unprivileged` (chapitre 2) tourne déjà sous l'utilisateur `nginx` (UID 101) et écoute sur 8080 :

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: durci
  namespace: ch9
spec:
  automountServiceAccountToken: false     # pas d'accès à l'API : inutile pour un serveur web
  securityContext:
    runAsNonRoot: true                    # refuser de démarrer si l'image tourne en root
    runAsUser: 101                        # utilisateur nginx de l'image
    runAsGroup: 101
    seccompProfile:
      type: RuntimeDefault                # filtre d'appels système par défaut du runtime
  containers:
  - name: web
    image: docker.io/nginxinc/nginx-unprivileged:1.28-alpine
    ports:
    - containerPort: 8080
    securityContext:
      allowPrivilegeEscalation: false     # pas de setuid/sudo pour gagner des droits
      readOnlyRootFilesystem: true        # image en lecture seule
      capabilities:
        drop: ["ALL"]
    volumeMounts:
    - name: tmp
      mountPath: /tmp                     # nginx écrit son cache et son PID ici
  volumes:
  - name: tmp
    emptyDir: {}
```

```bash
kubectl apply -f durci.yaml
kubectl -n ch9 exec durci -- id
kubectl -n ch9 exec durci -- grep -E 'CapEff|NoNewPrivs|Seccomp:' /proc/1/status
kubectl -n ch9 exec durci -- touch /etc/essai
kubectl -n ch9 exec durci -- touch /tmp/essai && echo "/tmp : écriture possible"
kubectl -n ch9 exec durci -- ls /var/run/secrets/kubernetes.io/serviceaccount
```

```
uid=101(nginx) gid=101(nginx) groups=101(nginx)
CapEff:	0000000000000000
NoNewPrivs:	1
Seccomp:	2
touch: /etc/essai: Read-only file system
command terminated with exit code 1
/tmp : écriture possible
ls: /var/run/secrets/kubernetes.io/serviceaccount: No such file or directory
command terminated with exit code 1
```

Comparez avec le pod `web` créé en 9.1.1, sans aucun réglage :

```bash
kubectl -n ch9 exec deploy/web -- id
kubectl -n ch9 exec deploy/web -- grep -E 'CapEff|NoNewPrivs|Seccomp:' /proc/1/status
capsh --decode=00000000a80425fb
```

```
uid=0(root) gid=0(root) groups=0(root),1(bin),2(daemon),3(sys),4(adm),6(disk),10(wheel),11(floppy),20(dialout),26(tape),27(video)
CapEff:	00000000a80425fb
NoNewPrivs:	0
Seccomp:	0
0x00000000a80425fb=cap_chown,cap_dac_override,cap_fowner,cap_fsetid,cap_kill,cap_setgid,cap_setuid,cap_setpcap,cap_net_bind_service,cap_net_raw,cap_sys_chroot,cap_mknod,cap_audit_write,cap_setfcap
```

| | Pod par défaut | Pod durci |
|---|---|---|
| Utilisateur | root | 101 |
| Capabilities | 14 | **0** |
| Gain de privilèges | possible | **bloqué** (`NoNewPrivs: 1`) |
| seccomp | **désactivé** (`Seccomp: 0`) | filtre actif (`Seccomp: 2`) |
| Système de fichiers de l'image | modifiable | **lecture seule** |
| Jeton d'API | monté | absent |

> ⚠️ Contrairement à Podman, Kubernetes n'applique **aucun profil seccomp** par défaut (`Seccomp: 0`, *Unconfined*) : il faut le demander (`RuntimeDefault`). Les administrateurs peuvent changer ce défaut sur chaque nœud (option `seccompDefault` du kubelet), ce que k3s ne fait pas.

**`runAsNonRoot` refuse les images qui tournent en root.** Avec l'image `nginx` classique (`~/demos/09/root.yaml`) :

```bash
kubectl apply -f root.yaml
kubectl -n ch9 get pod root
kubectl -n ch9 get events --field-selector involvedObject.name=root,reason=Failed -o custom-columns=MESSAGE:.message
```

```
NAME   READY   STATUS                       RESTARTS   AGE
root   0/1     CreateContainerConfigError   0          12s
MESSAGE
Error: container has runAsNonRoot and image will run as root (pod: "root_ch9(56ea8958-…)", container: web)
```

Le kubelet lit l'utilisateur déclaré par l'image (`USER` du Containerfile) et refuse de démarrer. Deux solutions propres :

1. **Choisir ou construire une image non root** : `nginx-unprivileged`, ou un Containerfile avec `USER 1000` (chapitre 2). C'est la meilleure solution.
2. **Imposer un UID** avec `runAsUser`, si l'image fonctionne sous cet utilisateur (fichiers lisibles, ports > 1024, répertoires inscriptibles). À tester : beaucoup d'images écrivent dans des dossiers qui appartiennent à root.

> 💡 `readOnlyRootFilesystem` révèle **où** l'application écrit : il suffit de lire l'erreur `Read-only file system` dans les journaux, puis de monter un `emptyDir` à cet endroit (`/tmp`, un cache, un dossier de configuration générée). Le reste de l'image ne peut plus être modifié, même par un attaquant qui aurait pris le contrôle du processus.

### 9.2.2. Pod Security Admission (*privileged*, *baseline*, *restricted*)

Le `securityContext` est un **choix** de l'auteur du manifeste. Pour qu'il devienne une **règle**, Kubernetes intègre un contrôleur d'admission, **Pod Security Admission** (PSA), qui vérifie chaque pod au moment de sa création, selon trois **niveaux** définis par le projet Kubernetes (*Pod Security Standards*) :

| Niveau | Ce qu'il interdit | Pour qui |
|---|---|---|
| **`privileged`** | Rien | Composants système (CNI, agents de nœud), dans des namespaces dédiés |
| **`baseline`** | Les accès directs au nœud : namespaces de l'hôte (`hostNetwork`, `hostPID`…), conteneurs privilégiés, volumes `hostPath`, capabilities ajoutées au-delà des valeurs par défaut | Le minimum pour toute application |
| **`restricted`** | `baseline` + exige : `runAsNonRoot`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `seccompProfile` `RuntimeDefault` | Les applications, **par défaut** |

Le niveau se choisit **par namespace**, avec des labels, et pour trois **modes** :

| Label | Effet si un pod ne respecte pas le niveau |
|---|---|
| `pod-security.kubernetes.io/enforce` | Pod **refusé** |
| `pod-security.kubernetes.io/warn` | Accepté, avec un **avertissement** affiché à `kubectl` |
| `pod-security.kubernetes.io/audit` | Accepté, noté dans le journal d'audit de l'API |

```bash
kubectl create namespace ch9-restreint
kubectl label namespace ch9-restreint pod-security.kubernetes.io/enforce=restricted
kubectl -n ch9-restreint run classique --image=nginx:1.28-alpine
```

```
Error from server (Forbidden): pods "classique" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "classique" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "classique" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "classique" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "classique" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
```

Le refus liste **tout** ce qui manque, champ par champ. Le pod `durci` de la section précédente, lui, est accepté tel quel dans ce namespace.

**Avec un Deployment, le piège.** PSA vérifie les **pods**, pas les Deployments. Le Deployment est créé, avec un simple avertissement ; c'est le ReplicaSet qui échoue ensuite à créer ses pods, en silence :

```bash
kubectl -n ch9-restreint create deployment classique --image=nginx:1.28-alpine
kubectl -n ch9-restreint get deployment,rs,pods
kubectl -n ch9-restreint get events --field-selector reason=FailedCreate -o custom-columns=MESSAGE:.message
```

```
Warning: would violate PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "nginx" must set …), …
deployment.apps/classique created
NAME                        READY   UP-TO-DATE   AVAILABLE   AGE
deployment.apps/classique   0/1     0            0           10s

NAME                                   DESIRED   CURRENT   READY   AGE
replicaset.apps/classique-77585b798c   1         0         0       10s
MESSAGE
Error creating: pods "classique-77585b798c-qdkks" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (…), …
```

`0/1`, aucun pod, et la raison n'apparaît que dans les **événements du ReplicaSet**. Premier réflexe quand un Deployment n'a aucun pod : `kubectl get events` (chapitre 10).

**`baseline` en application, `restricted` en avertissement** : une bonne étape de transition.

```bash
kubectl create namespace ch9-base
kubectl label namespace ch9-base pod-security.kubernetes.io/enforce=baseline pod-security.kubernetes.io/warn=restricted
kubectl -n ch9-base run classique --image=nginx:1.28-alpine
kubectl -n ch9-base run hote --image=nginx:1.28-alpine --overrides='{"spec":{"hostNetwork":true}}'
```

```
Warning: would violate PodSecurity "restricted:latest": allowPrivilegeEscalation != false (…), unrestricted capabilities (…), runAsNonRoot != true (…), seccompProfile (…)
pod/classique created
Error from server (Forbidden): pods "hote" is forbidden: violates PodSecurity "baseline:latest": host namespaces (hostNetwork=true)
```

Le pod classique passe (avec la liste de ce qu'il faudrait corriger pour `restricted`) ; le pod qui demande le réseau de l'hôte est refusé par `baseline`.

**Avant de durcir un namespace existant**, un essai à blanc (`--dry-run=server`) liste les pods qui ne passeraient pas :

```bash
kubectl label namespace ch9-base pod-security.kubernetes.io/enforce=restricted --dry-run=server --overwrite
```

```
Warning: existing pods in namespace "ch9-base" violate the new PodSecurity enforce level "restricted:latest"
Warning: classique: allowPrivilegeEscalation != false, unrestricted capabilities, runAsNonRoot != true, seccompProfile
namespace/ch9-base labeled (server dry run)
```

> 📌 **À retenir** : un label sur le namespace suffit. Les pods **existants** ne sont pas arrêtés : PSA ne contrôle que les **créations**. Un pod non conforme qui redémarre (même pod) continue ; mais le prochain `rollout`, ou la recréation après une panne de nœud, échouera. Durcissez les manifestes, puis passez le namespace en `enforce`.

> 💡 PSA ne connaît que ces trois niveaux, appliqués tels quels. Pour des règles propres à l'entreprise (registres autorisés, labels obligatoires, limites de ressources imposées…), on ajoute un moteur de politiques : **Kyverno**, **OPA Gatekeeper**, ou les **ValidatingAdmissionPolicies** intégrées à Kubernetes.

---

## 9.3. Réseau

### 9.3.1. NetworkPolicies

Par défaut, **tout pod peut joindre tout pod**, dans tous les namespaces (chapitre 6 : un namespace n'isole pas le réseau). Une **NetworkPolicy** restreint les flux, en entrée (*Ingress*) et en sortie (*Egress*) des pods qu'elle sélectionne.

Le modèle :

| Règle | Conséquence |
|---|---|
| Un pod **sélectionné** par au moins une NetworkPolicy de type *Ingress* devient **isolé en entrée** | Seul ce qu'une politique autorise passe |
| Idem en sortie avec *Egress* | |
| Un pod sélectionné par **aucune** politique | Tout est permis (comportement par défaut) |
| Les politiques s'**additionnent** | Pas d'ordre, pas d'interdiction explicite : on n'écrit que des autorisations |
| La réponse à une connexion autorisée passe toujours | Les règles portent sur l'**ouverture** des connexions |

> ⚠️ Les NetworkPolicies sont appliquées par le **plugin réseau**, pas par l'API : un plugin qui ne les gère pas les accepte… et les ignore. Flannel seul ne les gère pas ; **k3s** ajoute son propre contrôleur (issu de *kube-router*), qui les traduit en règles `iptables` sur chaque nœud (`Starting network policy controller` dans le journal de k3s). Calico et Cilium les gèrent aussi.

**Trois tiers factices** (`~/demos/09/trois-tiers.yaml` : pods `web`, `api`, `db` et Services `api`, `db`, dans le namespace `ch9-reseau`), et un script qui teste chaque flux (`~/demos/09/tester.sh`) :

```bash
kubectl create namespace ch9-reseau
kubectl apply -f trois-tiers.yaml
kubectl -n ch9 run client --image=busybox:1.37 -- sleep 3600      # un pod dans un autre namespace
bash tester.sh
```

```
ch9-reseau/web         → http://api                         : ouvert
ch9-reseau/web         → http://db                          : ouvert
ch9-reseau/api         → http://db                          : ouvert
ch9-reseau/db          → http://api                         : ouvert
ch9/client             → http://api.ch9-reseau              : ouvert
ch9-reseau/web         → http://example.com                 : ouvert
```

On veut : `web → api → db`, et rien d'autre. La méthode classique : **tout interdire**, puis **autoriser** chaque flux voulu (`~/demos/09/politiques.yaml`) :

```yaml
# 1. Tout interdire dans le namespace, en entrée comme en sortie
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: tout-interdire
  namespace: ch9-reseau
spec:
  podSelector: {}               # tous les pods du namespace
  policyTypes: [Ingress, Egress]
---
# 2. Autoriser la résolution DNS (CoreDNS, dans kube-system) pour tous les pods
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: autoriser-dns
  namespace: ch9-reseau
spec:
  podSelector: {}
  policyTypes: [Egress]
  egress:
  - to:
    - namespaceSelector:
        matchLabels: { kubernetes.io/metadata.name: kube-system }
      podSelector:
        matchLabels: { k8s-app: kube-dns }
    ports:
    - { protocol: UDP, port: 53 }
    - { protocol: TCP, port: 53 }
---
# 3. web → api : sortie de web vers api, entrée de api depuis web
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: web-vers-api
  namespace: ch9-reseau
spec:
  podSelector:
    matchLabels: { tier: web }
  policyTypes: [Egress]
  egress:
  - to:
    - podSelector:
        matchLabels: { tier: api }
    ports:
    - { protocol: TCP, port: 80 }
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: api-depuis-web
  namespace: ch9-reseau
spec:
  podSelector:
    matchLabels: { tier: api }
  policyTypes: [Ingress, Egress]
  ingress:
  - from:
    - podSelector:
        matchLabels: { tier: web }
    ports:
    - { protocol: TCP, port: 80 }
  egress:                       # api → db
  - to:
    - podSelector:
        matchLabels: { tier: db }
    ports:
    - { protocol: TCP, port: 80 }
---
# 4. db : n'accepte que api
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: db-depuis-api
  namespace: ch9-reseau
spec:
  podSelector:
    matchLabels: { tier: db }
  policyTypes: [Ingress]
  ingress:
  - from:
    - podSelector:
        matchLabels: { tier: api }
    ports:
    - { protocol: TCP, port: 80 }
```

```bash
kubectl apply -f politiques.yaml
bash tester.sh
```

```
ch9-reseau/web         → http://api                         : ouvert
ch9-reseau/web         → http://db                          : BLOQUÉ
ch9-reseau/api         → http://db                          : ouvert
ch9-reseau/db          → http://api                         : BLOQUÉ
ch9/client             → http://api.ch9-reseau              : BLOQUÉ
ch9-reseau/web         → http://example.com                 : BLOQUÉ
```

Les règles s'appliquent immédiatement. Un flux, pour passer, doit être autorisé **des deux côtés** : en **sortie** du pod qui appelle (s'il est isolé en sortie) **et** en **entrée** du pod appelé (s'il est isolé en entrée).

**N'oubliez pas le DNS.** Sans la politique `autoriser-dns`, les pods isolés en sortie ne peuvent plus résoudre les noms :

```bash
kubectl -n ch9-reseau delete networkpolicy autoriser-dns
kubectl -n ch9-reseau exec web -- wget -q -O /dev/null -T 3 http://api
kubectl -n ch9-reseau exec web -- wget -q -O /dev/null -T 3 http://$(kubectl -n ch9-reseau get service api -o jsonpath='{.spec.clusterIP}') && echo "par adresse IP : ouvert"
```

```
wget: bad address 'api'
command terminated with exit code 1
par adresse IP : ouvert
```

Le flux `web → api` est toujours autorisé (par adresse IP, il passe), mais le **nom** ne se résout plus : la requête DNS vers CoreDNS est bloquée. C'est la première chose à vérifier quand « plus rien ne marche » après une politique de sortie.

Les sélecteurs utilisables dans `from` / `to` :

| Sélecteur | Désigne |
|---|---|
| `podSelector` | Des pods **du même namespace** que la politique |
| `namespaceSelector` | Tous les pods des namespaces sélectionnés (label `kubernetes.io/metadata.name` : posé automatiquement sur chaque namespace) |
| `namespaceSelector` **et** `podSelector` dans le **même** élément | Ces pods-là, dans ces namespaces-là |
| `ipBlock` | Des adresses IP hors du cluster (`cidr: 192.168.56.0/24`) |

> ⚠️ Un tiret change tout. `- namespaceSelector: … podSelector: …` (un seul élément) = les pods X **dans** les namespaces Y. `- namespaceSelector: …` puis `- podSelector: …` (deux éléments) = **tous** les pods des namespaces Y, **ou** les pods X du namespace courant. Relisez l'indentation de vos politiques.

> 💡 Pour un site publié par un Ingress (chapitre 8), le pod `web` doit accepter les connexions du **contrôleur d'Ingress** : `namespaceSelector` `kube-system` + `podSelector` `app.kubernetes.io/name: traefik`. C'est l'objet de l'exercice d'application.

> 📌 **À retenir** : sans NetworkPolicy, le réseau des pods est **plat**. Une politique « tout interdire » par namespace, puis une autorisation par flux réellement nécessaire, DNS compris.

---

## 9.4. Chaîne d'approvisionnement

Un conteneur durci et isolé exécute quand même le contenu de son **image** : la sécurité commence avant le cluster.

### 9.4.1. Images : provenance, scan, registres autorisés

| Question | Bonnes pratiques |
|---|---|
| **D'où vient l'image ?** | Images officielles ou d'éditeurs vérifiés ; registre interne de l'entreprise (miroir des images validées) ; référence par **digest** (`image@sha256:…`) pour être sûr de déployer exactement l'image testée |
| **A-t-elle été modifiée ?** | **Signatures** : l'éditeur signe l'image (**cosign**, projet Sigstore), le cluster vérifie la signature à l'admission |
| **Que contient-elle ?** | Images **minimales** (alpine, *distroless*, `-slim`) : moins de paquets = moins de failles ; **SBOM** (liste des composants) ; **scan** des vulnérabilités connues (CVE) |
| **Qui peut déployer quoi ?** | Politique d'admission (Kyverno, Gatekeeper) : seuls les registres autorisés, pas de tag `latest`, signature obligatoire |

**Scanner une image avec Trivy.** Trivy (Aqua Security, libre) compare les paquets d'une image à des bases de vulnérabilités publiques. Il se lance lui-même dans un conteneur, sans rien installer (la base de vulnérabilités est gardée dans un volume) :

```bash
podman volume create trivy-cache
podman run --rm -v trivy-cache:/root/.cache docker.io/aquasec/trivy:latest \
  image --quiet --severity HIGH,CRITICAL --scanners vuln nginx:1.29-alpine
```

```
Report Summary

┌───────────────────────────────────┬────────┬─────────────────┐
│              Target               │  Type  │ Vulnerabilities │
├───────────────────────────────────┼────────┼─────────────────┤
│ nginx:1.29-alpine (alpine 3.23.4) │ alpine │       72        │
└───────────────────────────────────┴────────┴─────────────────┘
…
```

Suivi du tableau détaillé : paquet, identifiant CVE, gravité, version installée, **version corrigée**. Comparaison de quelques images du cours (failles de gravité haute et critique, relevé du 14 décembre 2026 ; Trivy 0.77) :

| Image | Base | CRITICAL | HIGH |
|---|---|---|---|
| `nginx:1.28-alpine` | Alpine 3.23.3 | 8 | 91 |
| `nginx:1.29-alpine` | Alpine 3.23.4 | 1 | 71 |
| `cp1:5000/backend:1.0` | `node:22` (Debian complète) + dépendances npm | 29 | 830 |

Deux leçons : **mettre à jour** réduit les failles (1.28 → 1.29), et une image construite sur une base **complète** (`node:22` : compilateurs, outils, centaines de paquets) en traîne bien davantage qu'une base minimale (`node:22-alpine`, `node:22-slim`).

> ⚠️ Un nombre de CVE n'est pas un niveau de risque : beaucoup concernent des bibliothèques que l'application n'utilise pas. Mais c'est un **indicateur** à suivre dans le temps, et un scan en intégration continue (`trivy image --exit-code 1 --severity CRITICAL`) bloque une image qui régresse. Les résultats changent **chaque jour** : de nouvelles failles sont publiées en permanence.

### 9.4.2. Secrets au repos et gestion externe des secrets

Le chapitre 7 l'a montré : un Secret est **encodé** (base64), pas chiffré. Sa protection repose sur trois niveaux :

| Niveau | Mesure |
|---|---|
| **Accès par l'API** | **RBAC** : le rôle `view` exclut les Secrets ; ne donner `get secrets` qu'à ce qui en a besoin ; `create pods` équivaut à pouvoir utiliser les Secrets du namespace |
| **Stockage** (etcd, SQLite) | **Chiffrement au repos** : l'API server chiffre les Secrets avant de les écrire dans la base |
| **Origine** | Ne pas versionner les Secrets en clair dans Git ; les gérer dans un **coffre-fort** externe |

**Le chiffrement au repos dans k3s.** Il s'active à l'installation du serveur (option `--secrets-encryption`), puis se gère avec la commande `k3s secrets-encrypt` (rotation des clés). État du labo :

```bash
sudo k3s secrets-encrypt status
```

```
Encryption Status: Disabled, no configuration file found
```

Désactivé dans le labo, comme dans une installation par défaut. En production, on l'active dès l'installation ; les services Kubernetes managés (EKS, AKS, GKE) le proposent, souvent avec une clé gérée par le fournisseur de cloud (KMS).

**La gestion externe des secrets** évite que les mots de passe vivent dans des fichiers YAML :

| Outil | Principe |
|---|---|
| **Sealed Secrets** | On chiffre le Secret avec la clé publique du cluster : le `SealedSecret` obtenu peut aller dans Git ; seul le contrôleur du cluster sait le déchiffrer |
| **External Secrets Operator** | Un objet `ExternalSecret` décrit **où** chercher la valeur (HashiCorp **Vault**, AWS Secrets Manager, Azure Key Vault…) ; l'opérateur crée et met à jour le Secret Kubernetes |
| **SOPS** | Chiffre les valeurs dans les fichiers YAML du dépôt, déchiffrées au déploiement (avec Argo CD, Flux, Helm) |
| **Pilote CSI de secrets** | Monte les secrets du coffre-fort directement en fichiers dans le pod, sans objet Secret |

Ces outils reposent sur les **opérateurs** et les **CRD** (chapitre 11).

> 📌 **À retenir** : la sécurité d'une application sur Kubernetes = identité et droits **minimaux** (RBAC, pas de jeton inutile) + pods **durcis** (`securityContext`, imposé par PSA `restricted`) + réseau **cloisonné** (NetworkPolicies) + images **maîtrisées** (provenance, scan, mises à jour) + secrets **protégés** (RBAC, chiffrement, coffre-fort).

---

## Résumé

| Notion | À retenir |
|---|---|
| Authentification | Utilisateurs : hors Kubernetes (certificats, OIDC) ; ServiceAccounts : objets, jetons à durée limitée |
| Jeton monté | Par défaut dans chaque pod ; `automountServiceAccountToken: false` sauf besoin |
| RBAC | Role/ClusterRole (quoi) + RoleBinding/ClusterRoleBinding (qui, où) ; additif |
| Rôles prédéfinis | `view` (sans Secrets), `edit`, `admin`, `cluster-admin` |
| Vérifier | `kubectl auth can-i … --as=…`, `--list` ; erreurs `Forbidden` explicites |
| `securityContext` | `runAsNonRoot`, `runAsUser`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `drop: ["ALL"]`, `seccompProfile: RuntimeDefault` |
| Défauts de Kubernetes | Root (selon l'image), 14 capabilities, **pas de seccomp**, jeton monté, réseau ouvert |
| PSA | Labels de namespace : `enforce` / `warn` / `audit` × `privileged` / `baseline` / `restricted` |
| PSA et Deployments | Deployment créé, pods refusés : voir les événements du ReplicaSet |
| NetworkPolicy | Pod sélectionné = isolé ; on n'écrit que des autorisations ; penser au DNS |
| Application | Par le plugin réseau (k3s : contrôleur intégré) |
| Images | Provenance, digest, signature (cosign), images minimales, scan (Trivy) |
| Secrets | RBAC, chiffrement au repos (`--secrets-encryption`), coffre-fort externe |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Authentification** | Vérification de l'identité de l'auteur d'une requête |
| **Autorisation** | Décision d'accepter ou non une requête authentifiée (RBAC) |
| **Admission** | Contrôle (et éventuellement modification) d'un objet avant son enregistrement |
| **ServiceAccount** | Identité, dans un namespace, destinée aux programmes (pods, outils) |
| **Jeton** (*token*) | Preuve d'identité d'un ServiceAccount (JWT signé, à durée limitée) |
| **RBAC** | Contrôle d'accès à base de rôles |
| **Role / ClusterRole** | Ensemble de règles (verbes × ressources), dans un namespace / pour le cluster |
| **RoleBinding / ClusterRoleBinding** | Attribution d'un rôle à des sujets, dans un namespace / dans tout le cluster |
| **Moindre privilège** | Ne donner que les droits strictement nécessaires |
| **`securityContext`** | Réglages de sécurité d'un pod ou d'un conteneur |
| **Capability** | Fragment des pouvoirs de root, attribuable séparément |
| **seccomp** | Filtre des appels système autorisés à un processus |
| **Pod Security Standards** | Trois niveaux de sécurité des pods : *privileged*, *baseline*, *restricted* |
| **Pod Security Admission** | Contrôleur intégré qui applique ces niveaux, par namespace |
| **NetworkPolicy** | Objet qui autorise des flux réseau vers ou depuis des pods |
| **CVE** | Identifiant public d'une vulnérabilité connue |
| **SBOM** | Liste des composants d'un logiciel ou d'une image |
| **cosign** | Outil de signature et de vérification d'images (projet Sigstore) |
| **Trivy** | Scanner de vulnérabilités d'images, de fichiers et de clusters |
| **Chiffrement au repos** | Chiffrement des données dans la base du cluster |

---

## Travaux pratiques

> Sur **`cp1`**, en tant que `vagrant`, dans des namespaces `tp9` et `tp9-*`, supprimés à la fin. Solutions : [Exercices/09_SecuriteKubernetes.md](Exercices/09_SecuriteKubernetes.md).

### TP 1 — Un collègue en lecture seule (TP 9.1)

1. Créez le namespace `tp9` et un Deployment `web` (`nginx:1.28-alpine`, 2 répliques). Créez un ServiceAccount `support`.
2. Donnez-lui la lecture du namespace `tp9` (rôle prédéfini adapté). Vérifiez avec `kubectl auth can-i` : peut-il lister les pods ? lire leurs journaux ? lire les Secrets ? supprimer un pod ? lister les pods de `default` ?
3. Construisez un kubeconfig `~/tp9/support.kubeconfig` (cluster `https://192.168.56.121:6443`, autorité de certification du cluster, jeton du compte valable 1 h, namespace par défaut `tp9`) **sans afficher le jeton**. Utilisez-le pour lister les pods, puis tentez de supprimer le Deployment. Lisez le message d'erreur.
4. L'équipe de support doit aussi pouvoir **redémarrer** l'application (`kubectl rollout restart`). Quel verbe, sur quelle ressource ? Écrivez un Role `redemarreur` minimal, attribuez-le, et vérifiez qu'elle ne peut toujours pas supprimer. Peut-elle, avec ce même droit, changer l'image ? Qu'en concluez-vous sur la finesse du RBAC ?
5. Votre kubeconfig habituel est-il resté intact ? Quelles identités voyez-vous avec `kubectl auth whoami` et `KUBECONFIG=… kubectl auth whoami` ?

### TP 2 — Un namespace *restricted* (TP 9.2)

1. Créez le namespace `tp9-dur`, en `enforce=restricted`. Tentez d'y lancer `nginx:1.28-alpine`. Que manque-t-il ?
2. Écrivez un Deployment `site` (2 répliques) qui y fonctionne, avec `nginxinc/nginx-unprivileged:1.28-alpine` : utilisateur non root, aucune capability, pas de gain de privilèges, seccomp, système de fichiers en lecture seule, pas de jeton d'API. Que faut-il rendre inscriptible ?
3. Vérifiez dans un des pods : utilisateur, capabilities, `NoNewPrivs`, seccomp, écriture refusée dans `/usr/share/nginx/html`.
4. Avant de passer le namespace `tp9` (TP 1) en `restricted`, faites un essai à blanc. Quels pods posent problème ?

### TP 3 — Cloisonner le réseau

1. Dans `tp9-dur`, ajoutez un Service `site` et un pod `client` (`busybox:1.37`, label `role: client`, durci pour être accepté). Ajoutez un pod `intrus` (même image, sans label). Vérifiez que les deux joignent `http://site:8080`.
2. Écrivez les NetworkPolicies : tout interdire dans `tp9-dur` ; DNS autorisé ; `site` n'accepte que les pods `role: client` ; `client` peut appeler `site`. Vérifiez : `client` → `site` ouvert, `intrus` → `site` bloqué, `client` → `http://example.com` bloqué.
3. Supprimez la politique DNS : que devient `client` → `site` ? Et par adresse IP ?

### TP 4 — Images (si le temps le permet)

1. Scannez avec Trivy (dans un conteneur Podman) `nginx:1.28-alpine` et `nginxinc/nginx-unprivileged:1.28-alpine`, en ne gardant que les gravités `HIGH` et `CRITICAL`. Laquelle choisiriez-vous ?
2. Scannez `docker.io/library/python:3.13-slim` et `docker.io/library/python:3.13-alpine`. Que concluez-vous sur le choix d'une image de base ?
3. Quel est l'état du chiffrement au repos des Secrets dans le cluster du labo ?

### Exercice d'application

> **[Boutique, saison 6](exercices/09_SecuriteKubernetes/boutique/README.md)** : sécuriser la boutique : namespace en Pod Security `restricted`, durcissement de la base, de l'API (image qui tourne en root) et du frontend, comptes de service sans jeton, NetworkPolicies `Traefik → web → api → db`, et un compte « support » en lecture seule. Corrigé : [exercices/solutions/09_SecuriteKubernetes/boutique/](exercices/solutions/09_SecuriteKubernetes/boutique/README.md).

---

➡️ **Chapitre suivant** : [10. Dépannage](10_Depannage.md)
