# Chapitre 10 — Dépannage

> **Objectifs du chapitre**
>
> À la fin de ce chapitre, vous serez capable de :
> - appliquer une **méthode** de diagnostic : `get` → `describe` → `logs` → `events` ;
> - lire l'**état** d'un pod (`STATUS`) et savoir **où** chercher la cause ;
> - diagnostiquer un pod `Pending`, `ImagePullBackOff`, `CrashLoopBackOff`, `CreateContainerConfigError`, `OOMKilled` ;
> - diagnostiquer un **Service** qui ne répond pas et un **Ingress** en erreur (404, 503) ;
> - examiner un conteneur **sans shell** avec `kubectl debug` (conteneur éphémère, copie de pod).

> 💡 Prérequis : chapitres 5 à 8. Ce chapitre est l'équivalent Kubernetes du chapitre 9 de la formation Docker (dépannage). Les commandes se lancent sur **`cp1`**, dans le namespace `ch10`. Les manifestes cassés des exemples sont dans `~/demos/10/`.

---

## Sommaire

- [Une panne, quatre questions](#une-panne-quatre-questions)
- [10.1. Méthode](#101-méthode)
  - [10.1.1. `get` → `describe` → `logs` → `events`](#1011-get--describe--logs--events)
  - [10.1.2. `kubectl debug` et conteneurs éphémères](#1012-kubectl-debug-et-conteneurs-éphémères)
- [10.2. Pannes typiques](#102-pannes-typiques)
  - [10.2.1. `Pending` : ressources, nœuds, volumes](#1021-pending--ressources-nœuds-volumes)
  - [10.2.2. `ImagePullBackOff` et `ErrImagePull`](#1022-imagepullbackoff-et-errimagepull)
  - [10.2.3. `CrashLoopBackOff` et `OOMKilled`](#1023-crashloopbackoff-et-oomkilled)
  - [10.2.4. Service sans endpoints, Ingress en erreur](#1024-service-sans-endpoints-ingress-en-erreur)
- [Résumé](#résumé)
- [Glossaire](#glossaire)
- [Travaux pratiques](#travaux-pratiques)

---

## Une panne, quatre questions

Un pod qui ne fonctionne pas est passé par une suite d'étapes, chacune confiée à un composant différent (chapitre 5). Le dépannage consiste à trouver **la première étape qui a échoué** :

```
  kubectl apply            ① L'objet est-il accepté par l'API ?          → erreur immédiate de kubectl
        │
        ▼
  scheduler                ② Le pod a-t-il un nœud ?                     → Pending
        │
        ▼
  kubelet du nœud          ③ L'image est-elle tirée, le conteneur créé ? → ErrImagePull, ImagePullBackOff,
        │                                                                   CreateContainerConfigError, RunContainerError
        ▼
  l'application            ④ Le processus tient-il ? Est-il prêt ?       → CrashLoopBackOff, OOMKilled, Completed,
        │                                                                   0/1 (readiness)
        ▼
  Service, Ingress         ⑤ Le trafic arrive-t-il jusqu'au pod ?        → timeout, connection refused, 404, 503
```

Les étapes ① à ③ relèvent de **Kubernetes** : les **événements** (`describe`) disent tout. L'étape ④ relève de **l'application** : ce sont ses **journaux** (`logs`) qui parlent. L'étape ⑤ relève de la **configuration réseau** : on compare les **labels**, les **ports** et les **noms**.

---

## 10.1. Méthode

### 10.1.1. `get` → `describe` → `logs` → `events`

| Étape | Commande | Ce qu'on y cherche |
|---|---|---|
| 1. Vue d'ensemble | `kubectl get pods -o wide` | `STATUS`, `READY`, `RESTARTS`, le **nœud** (vide = pas placé) |
| 2. Détail | `kubectl describe pod <pod>` | La section **`Events`** (en bas), `State` / `Last State` et leur `Reason` / `Exit Code` |
| 3. Application | `kubectl logs <pod>` (`--previous` si le conteneur a redémarré et tourne de nouveau) | Le message d'erreur de l'application |
| 4. Contexte | `kubectl events -n <ns>` ou `kubectl get events --sort-by=.lastTimestamp` | Ce qui s'est passé autour : autres pods, nœuds, volumes, mises à jour |

Un banc de pannes (`~/demos/10/pannes.yaml`) : sept pods, sept problèmes différents.

```bash
kubectl create namespace ch10
kubectl apply -f pannes.yaml
kubectl -n ch10 get pods -o wide
```

```
NAME              READY   STATUS                       RESTARTS      AGE   IP            NODE
p1-selecteur      0/1     Pending                      0             40s   <none>        <none>
p2-faute-frappe   0/1     ErrImagePull                 0             40s   10.42.0.152   cp1
p3-registre       0/1     ErrImagePull                 0             40s   10.42.2.158   node2
p4-commande       0/1     CrashLoopBackOff             2 (26s ago)   40s   10.42.0.153   cp1
p5-secret         0/1     CreateContainerConfigError   0             40s   10.42.1.169   node1
p6-pvc            0/1     Pending                      0             40s   <none>        <none>
p7-binaire        0/1     RunContainerError            3 (2s ago)    40s   10.42.2.159   node2
```

La colonne `STATUS` résume l'étape atteinte, et oriente la suite :

| `STATUS` | Étape en échec | Où regarder |
|---|---|---|
| `Pending` (sans nœud) | ② Placement | `describe` → `FailedScheduling` |
| `ContainerCreating` (qui dure) | ③ Volume, réseau | `describe` → `FailedMount`, `FailedCreatePodSandBox` |
| `ErrImagePull`, `ImagePullBackOff` | ③ Image | `describe` → `Failed to pull image` |
| `CreateContainerConfigError` | ③ Configuration | `describe` → Secret ou ConfigMap introuvable, clé absente |
| `RunContainerError` | ③ Démarrage du processus | `describe` → commande introuvable, droits |
| `CrashLoopBackOff`, `Error` | ④ Le processus s'arrête en erreur | `logs`, `Last State` → `Exit Code` |
| `OOMKilled` | ④ Limite mémoire dépassée | `Last State` → `OOMKilled`, code 137 ; `kubectl top` |
| `Completed` (en boucle) | ④ Le processus s'arrête **sans** erreur | `logs` : l'application a-t-elle une raison de s'arrêter ? |
| `Running` mais `0/1` | ④ Sonde *readiness* en échec | `describe` → `Unhealthy` |
| `Running`, `RESTARTS` qui augmente | ④ Sonde *liveness* en échec, ou plantages | `describe` → `Unhealthy`, `Killing` ; `logs --previous` |
| `Terminating` (qui dure) | Arrêt bloqué (nœud injoignable, *finalizer*) | `describe`, état du nœud |

> 💡 `-BackOff` signifie « Kubernetes réessaie, en espaçant les tentatives » (10 s, 20 s, 40 s… jusqu'à 5 minutes). `ErrImagePull` puis `ImagePullBackOff`, `Error` puis `CrashLoopBackOff` : c'est la **même** panne, à deux moments.

**Les événements** sont la mémoire du cluster : chaque composant (scheduler, kubelet, contrôleurs) y écrit ce qu'il fait et ce qui échoue. `describe` affiche ceux de l'objet ; `kubectl events` ceux d'un namespace, triés :

```bash
kubectl -n ch10 events --for pod/p2-faute-frappe
```

```
26s (x2 over 40s)   Normal    Pulling     Pod/p2-faute-frappe   Pulling image "nginx:1.28-alpnie"
25s (x2 over 39s)   Warning   Failed      Pod/p2-faute-frappe   Failed to pull image "nginx:1.28-alpnie": rpc error: code = NotFound desc = failed to pull and unpack image "docker.io/library/nginx:1.28-alpnie": …
25s (x2 over 39s)   Warning   Failed      Pod/p2-faute-frappe   Error: ErrImagePull
10s (x2 over 39s)   Normal    BackOff     Pod/p2-faute-frappe   Back-off pulling image "nginx:1.28-alpnie"
10s (x2 over 39s)   Warning   Failed      Pod/p2-faute-frappe   Error: ImagePullBackOff
```

| Astuce | Commande |
|---|---|
| Seulement les problèmes, tout le cluster | `kubectl get events -A --field-selector type=Warning` |
| Les événements d'un objet | `kubectl events --for deployment/web` |
| L'état exact d'un conteneur, en JSON | `kubectl get pod <pod> -o jsonpath='{.status.containerStatuses[0].state}'` |
| Pourquoi le **dernier** conteneur s'est arrêté | `kubectl get pod <pod> -o jsonpath='{.status.containerStatuses[0].lastState}'` |

> ⚠️ Les événements ne sont conservés qu'**une heure**. Pour une panne de la nuit, il faut une collecte externe (journaux et métriques centralisés). Et un pod **supprimé** emporte ses journaux : avant de supprimer un pod en panne « pour voir s'il repart », lisez ses journaux.

### 10.1.2. `kubectl debug` et conteneurs éphémères

Les images de production sont de plus en plus **minimales** (*distroless*) : pas de shell, pas d'outils. `kubectl exec` n'y sert plus à rien :

```bash
kubectl -n ch10 run sans-shell --image=cgr.dev/chainguard/nginx:latest
kubectl -n ch10 exec sans-shell -- sh -c ps
```

```
error: Internal error occurred: … exec: "sh": executable file not found in $PATH
```

**Conteneur éphémère.** `kubectl debug` **ajoute** au pod, sans le redémarrer, un conteneur temporaire avec les outils voulus. Avec `--target`, il partage les **processus** du conteneur visé :

En séance, on l'ouvre en interactif (`-it -- sh`). Ici, la commande est passée directement, et on lit sa sortie dans les journaux du conteneur éphémère :

```bash
kubectl -n ch10 debug sans-shell --image=busybox:1.37 --target=sans-shell --container=outils --attach=false \
  -- sh -c "ps; echo ---; wget -qO- -T2 http://127.0.0.1:8080 | head -4"
kubectl -n ch10 logs sans-shell -c outils
```

```
Targeting container "sans-shell". If you don't see processes from this container it may be because the container runtime doesn't support this feature.
PID   USER     TIME  COMMAND
    1 65532     0:00 nginx: master process /usr/sbin/nginx -c /etc/nginx/nginx.conf -e /dev/stderr -g daemon off;
    8 65532     0:00 nginx: worker process
    9 65532     0:00 nginx: worker process
   16 root      0:00 sh -c ps; echo ---; wget -qO- -T2 http://127.0.0.1:8080 | head -4
   22 root      0:00 ps
---
<!DOCTYPE html>
<html>
<head>
<title>Welcome to nginx!</title>
```

On voit les processus de nginx (UID 65532, non root) et on interroge le serveur sur `127.0.0.1` : le conteneur éphémère partage le **réseau** du pod, comme tous ses conteneurs (chapitre 6). Il reste listé dans `spec.ephemeralContainers`, terminé ; il disparaîtra avec le pod.

**Copie de pod.** Pour un pod qui **plante** au démarrage, on ne peut pas entrer dedans. `--copy-to` crée une **copie** du pod en changeant sa commande, pour l'examiner tranquillement :

```bash
kubectl -n ch10 debug p4-commande --copy-to=p4-copie --container=app -- sh -c "sleep 3600"
kubectl -n ch10 exec p4-copie -- ls /config
```

```
ls: /config: No such file or directory
```

La copie démarre (sa commande ne fait que dormir) et confirme le diagnostic : le dossier `/config` attendu par l'application n'existe pas, il manque un volume. Supprimez la copie une fois l'enquête terminée.

| Commande | Usage |
|---|---|
| `kubectl debug <pod> --image=busybox --target=<conteneur> -it -- sh` | Outils dans un pod **qui tourne**, image sans shell |
| `kubectl debug <pod> --copy-to=<copie> --container=<c> -- sh -c "sleep 3600"` | Examiner un pod **qui plante**, sans le toucher |
| `kubectl debug <pod> --copy-to=<copie> --set-image=<c>=<image>` | Essayer une autre image |
| `kubectl run tmp --image=busybox:1.37 --rm -it --restart=Never -- sh` | Un **client** de test dans le réseau du cluster (DNS, Services) |

> 💡 Quand l'API server lui-même ne répond plus, `kubectl` est aveugle : on passe sur le nœud, avec `sudo k3s crictl ps -a`, `sudo k3s crictl logs <id>` et les journaux de k3s (`journalctl -u k3s` sur `cp1`, `-u k3s-agent` sur les autres), comme au chapitre 5.

---

## 10.2. Pannes typiques

### 10.2.1. `Pending` : ressources, nœuds, volumes

Un pod `Pending` **sans nœud** (`NODE` à `<none>`) n'a pas été placé. Le scheduler explique toujours pourquoi, dans l'événement `FailedScheduling`, nœud par nœud :

```bash
kubectl -n ch10 describe pod p1-selecteur | sed -n '/^Events:/,$p'
kubectl -n ch10 describe pod p6-pvc | sed -n '/^Events:/,$p'
```

```
  Warning  FailedScheduling  40s   default-scheduler  0/3 nodes are available: 3 node(s) didn't match Pod's node affinity/selector. preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
  Warning  FailedScheduling  40s   default-scheduler  0/3 nodes are available: persistentvolumeclaim "donnees" not found. not found
```

| Message `FailedScheduling` | Cause | Remède |
|---|---|---|
| `Insufficient cpu` / `Insufficient memory` | Les **requests** ne tiennent sur aucun nœud (chapitre 8) | Réduire les requests, libérer de la place, ajouter un nœud |
| `didn't match Pod's node affinity/selector` | `nodeSelector` ou affinité sans nœud correspondant | Corriger le label demandé, ou étiqueter un nœud (`kubectl label node`) |
| `had untolerated taint` | Nœud **marqué** (`kubectl cordon`, *taint* `NoSchedule`) | `uncordon`, ou *toleration* si c'est voulu |
| `persistentvolumeclaim "…" not found` | Le PVC n'existe pas (nom, namespace) | Créer le PVC, corriger le nom |
| `pod has unbound immediate PersistentVolumeClaims` | Le PVC n'est pas lié (pas de StorageClass, pas de PV qui convient) | `kubectl describe pvc` |
| `node(s) had volume node affinity conflict` | Le volume `local-path` est sur un nœud qui ne peut pas recevoir le pod (chapitre 7) | Rendre ce nœud disponible |

> 💡 Un pod `Pending` **avec** un nœud n'attend plus le scheduler : il attend son image ou son volume. Cherchez alors les événements du **kubelet** (`Pulling`, `FailedMount`).

### 10.2.2. `ImagePullBackOff` et `ErrImagePull`

Le kubelet n'arrive pas à tirer l'image. Le message complet (dans `describe`) donne la cause :

```bash
kubectl -n ch10 describe pod p3-registre | grep 'Failed to pull'
```

```
  Warning  Failed  27s (x2 over 40s)  kubelet  spec.containers{app}: Failed to pull image "cp1:5000/inexistante:1.0": rpc error: code = NotFound desc = failed to pull and unpack image "cp1:5000/inexistante:1.0": failed to resolve reference "cp1:5000/inexistante:1.0": cp1:5000/inexistante:1.0: not found
```

| Fin du message | Cause | Vérification |
|---|---|---|
| `not found` | Nom ou **étiquette** faux (faute de frappe, version qui n'existe pas) | `skopeo list-tags docker://<dépôt>` (chapitre 3) |
| `pull access denied`, `401 Unauthorized`, `403 Forbidden` | Registre **privé** : identifiants absents ou faux | Secret de type `docker-registry` et `imagePullSecrets` (chapitre 7) |
| `429 Too Many Requests` | Quota de Docker Hub dépassé | Miroir, compte, registre interne |
| `no such host`, `i/o timeout`, `connection refused` | Registre **injoignable** depuis le **nœud** | `curl` vers le registre depuis le nœud du pod |
| `http: server gave HTTP response to HTTPS client` | Registre en HTTP non déclaré | `/etc/rancher/k3s/registries.yaml` du **nœud** |

> ⚠️ C'est le **nœud** qui tire l'image, pas votre poste : une image présente dans votre Podman local n'est **pas** visible par le cluster. Il faut la pousser dans un registre que les nœuds joignent (`cp1:5000` dans le labo).

### 10.2.3. `CrashLoopBackOff` et `OOMKilled`

L'image est là, le conteneur démarre… et s'arrête. Kubernetes le relance, encore et encore. **C'est l'application qu'il faut interroger** : ses journaux, et son code de sortie.

```bash
kubectl -n ch10 logs p4-commande
kubectl -n ch10 get pod p4-commande -o jsonpath='{.status.containerStatuses[0].lastState.terminated}'
```

```
lecture de /config/app.conf
cat: can't open '/config/app.conf': No such file or directory
{"containerID":"containerd://4155…","exitCode":1,"finishedAt":"2026-12-14T13:57:10Z","reason":"Error","startedAt":"2026-12-14T13:57:10Z"}
```

> 💡 `kubectl logs` affiche le **dernier** conteneur du pod, même s'il est arrêté (`Error`, `CrashLoopBackOff`) : c'est en général celui qui a planté. `--previous` vise le conteneur **d'avant** : utile quand le conteneur a été relancé et **tourne** de nouveau (après un `OOMKilled` ou une sonde *liveness*, par exemple). Le kubelet ne conserve qu'un seul conteneur arrêté par pod : sur un pod qui plante en boucle, `--previous` répond souvent `unable to retrieve container logs`.

Le **code de sortie** oriente :

| Code | Signification | Piste |
|---|---|---|
| **0** (`Completed`) | L'application s'est **terminée normalement** | Ce n'est pas un service : elle n'a rien à faire (commande de test, base injoignable gérée « proprement » comme le backend de la boutique). Un Job serait plus adapté, ou il manque une dépendance |
| **1**, **2**… (`Error`) | Erreur de l'application | Journaux : configuration, fichier, dépendance |
| **126** / **127** | Commande non exécutable / introuvable | `command` ou `args` faux |
| **137** (`OOMKilled`) | Tué par le noyau : limite mémoire | `resources.limits.memory`, `kubectl top` (chapitre 8) |
| **137** (`Error`) | Tué par SIGKILL : sonde *liveness* en échec, arrêt forcé | Événements `Unhealthy` / `Killing` |
| **143** | Arrêté par SIGTERM | Arrêt demandé (mise à jour, suppression) : normal |

Deux pannes **voisines**, détectées avant même le lancement du processus (`RunContainerError`, `CreateContainerConfigError`) : le message est dans `describe`, pas dans les journaux (vides, le processus n'a jamais tourné).

```bash
kubectl -n ch10 get pod p7-binaire -o jsonpath='{.status.containerStatuses[0].state.waiting.message}'
kubectl -n ch10 describe pod p5-secret | grep Failed
```

```
failed to create containerd task: failed to create shim task: OCI runtime create failed: runc create failed: unable to start container process: error during container init: exec: "ngnix": executable file not found in $PATH
  Warning  Failed     3s (x5 over 41s)  kubelet            spec.containers{app}: Error: secret "db-creds" not found
```

> 💡 **Une sonde *liveness* mal réglée** produit aussi des redémarrages en boucle, avec une application parfaitement saine : sonde sur le mauvais port ou le mauvais chemin, ou délai trop court pour une application lente (chapitre 8). Les journaux de l'application n'ont alors rien d'anormal ; ce sont les événements `Unhealthy` qui parlent.

### 10.2.4. Service sans endpoints, Ingress en erreur

Le pod est `Running` et `1/1`, mais l'application est injoignable. On remonte le chemin du trafic, du pod vers l'extérieur (`~/demos/10/reseau.yaml`) :

```
 client ──► nom DNS ──► Service ──► EndpointSlice ──► pod:port
            (existe ?)  (sélecteur)  (adresses prêtes ?) (quelqu'un écoute ?)
```

```bash
kubectl -n ch10 get svc,endpointslices
for s in web web-selecteur web-port inconnu; do kubectl -n ch10 exec client -- wget -qO- -T3 http://$s; done
```

```
NAME                    TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)   AGE
service/web             ClusterIP   10.43.183.31    <none>        80/TCP    4s
service/web-port        ClusterIP   10.43.58.130    <none>        80/TCP    4s
service/web-selecteur   ClusterIP   10.43.181.255   <none>        80/TCP    4s

NAME                                                 ADDRESSTYPE   PORTS     ENDPOINTS                 AGE
endpointslice.discovery.k8s.io/web-dh2z2             IPv4          80        10.42.1.171,10.42.0.156   4s
endpointslice.discovery.k8s.io/web-port-czsbl        IPv4          8080      10.42.1.171,10.42.0.156   4s
endpointslice.discovery.k8s.io/web-selecteur-45kn4   IPv4          <unset>   <unset>                   4s
<!DOCTYPE html>                                                  ← web : fonctionne
wget: download timed out                                         ← web-selecteur
wget: can't connect to remote host (10.43.58.130): Connection refused   ← web-port
wget: bad address 'inconnu'                                      ← inconnu
```

| Symptôme (depuis un pod client) | Cause | Vérification |
|---|---|---|
| `bad address` | Le **nom** n'existe pas : faute de frappe, autre namespace (`<svc>.<ns>`) | `kubectl get svc -A` |
| Attente puis *timeout* | **Aucun endpoint** : le sélecteur ne correspond à aucun pod **prêt** | `kubectl get endpointslices` (`<unset>`) ; comparer `describe svc` (`Selector`) et `get pods --show-labels` |
| `Connection refused` | Endpoints présents, mais **rien n'écoute** sur le `targetPort` | `PORTS` de l'EndpointSlice ≠ port de l'application |

```bash
kubectl -n ch10 describe svc web-selecteur | grep -E 'Selector|Endpoints'
kubectl -n ch10 get pods -l app --show-labels
```

```
Selector:                 app=wbe
Endpoints:
NAME                   READY   STATUS    RESTARTS   AGE   LABELS
web-74bfd545bb-lsvvm   1/1     Running   0          8s    app=web,pod-template-hash=74bfd545bb
web-74bfd545bb-svw5n   1/1     Running   0          8s    app=web,pod-template-hash=74bfd545bb
```

> ⚠️ Un pod **non prêt** (sonde *readiness* en échec, `0/1`) n'est pas dans les endpoints **prêts** : même avec un sélecteur juste, le Service n'a alors personne à qui envoyer le trafic.

**Côté Ingress**, le code HTTP de Traefik indique l'étape fautive (`~/demos/10/reseau.yaml`, trois règles) :

```bash
for h in site vide ok; do curl -s -w ' [%{http_code}]\n' http://$h.192.168.56.121.nip.io/ | tail -2; done
kubectl -n ch10 describe ingress site | sed -n '/Rules/,/Annotations/p'
```

```
404 page not found
 [404]
no available server
 [503]
</html>
 [200]
Rules:
  Host                        Path  Backends
  ----                        ----  --------
  site.192.168.56.121.nip.io
                              /   wbe:80 (<error: services "wbe" not found>)
  vide.192.168.56.121.nip.io
                              /   web-selecteur:80 ()
  ok.192.168.56.121.nip.io
                              /   web:80 (10.42.1.171:80,10.42.0.156:80)
```

| Réponse | Cause | Vérification |
|---|---|---|
| `404 page not found` (texte brut) | Traefik n'a **pas de route** : nom d'hôte absent de l'Ingress, Service ou **port** de Service introuvable | `describe ingress` : `<error: …>` ; `ingressClassName` |
| `503` `no available server` | Route trouvée, mais **aucun endpoint prêt** derrière le Service | Comme pour un Service : sélecteur, readiness |
| `502` / `504` | Endpoint présent, mais l'application ne répond pas (port faux, application bloquée) | `targetPort`, journaux |
| 404 en **HTML** de l'application | Tout fonctionne jusqu'au pod ; c'est l'application qui ne connaît pas le **chemin** | Chemin transmis tel quel (chapitre 8) |
| Pas de réponse du tout | Le nom ne résout pas vers un nœud, ou le port 80 est filtré | `getent hosts <nom>`, `curl` sur l'IP d'un nœud avec l'en-tête `Host` |

> 📌 **À retenir** : dans `describe ingress`, chaque *backend* affiche entre parenthèses les **adresses** de ses pods. Vide : problème de Service ou de pods. `<error: …>` : le Service (ou son port) n'existe pas.

---

## Résumé

| Notion | À retenir |
|---|---|
| Méthode | `get` (état) → `describe` (événements) → `logs` (application) → `events` (contexte) |
| Étapes | API → scheduler (`Pending`) → kubelet (image, configuration) → application (plantage, sondes) → réseau |
| `Pending` sans nœud | `FailedScheduling` : ressources, sélecteur, *taint*, PVC |
| Image | `not found` (nom/étiquette), `401/403` (identifiants), réseau du **nœud** |
| Configuration | `CreateContainerConfigError` : Secret/ConfigMap/clé absents ; `RunContainerError` : commande introuvable |
| Plantage | `logs` (dernier conteneur, même arrêté ; `--previous` si relancé) et **code de sortie** : 0, 1, 127, 137 (OOM ou SIGKILL), 143 |
| Redémarrages sans erreur applicative | Sonde *liveness* mal réglée |
| Service | `bad address` (nom), *timeout* (aucun endpoint), `refused` (mauvais port) |
| Ingress | 404 Traefik (pas de route), 503 (pas d'endpoint), 404 HTML (chemin de l'application) |
| Image sans shell | `kubectl debug --target` (conteneur éphémère) ; pod qui plante : `--copy-to` |
| API injoignable | Sur le nœud : `crictl`, `journalctl -u k3s` / `k3s-agent` |

---

## Glossaire

| Terme | Définition |
|---|---|
| **Événement** (*event*) | Trace d'une action ou d'une erreur d'un composant, attachée à un objet, conservée une heure |
| ***BackOff*** | Nouvelles tentatives espacées (10 s, 20 s… 5 min) après un échec |
| **`CrashLoopBackOff`** | Le conteneur s'arrête à chaque démarrage ; Kubernetes espace les relances |
| **`ImagePullBackOff`** | Le tirage de l'image échoue ; Kubernetes espace les tentatives |
| **`CreateContainerConfigError`** | Le conteneur ne peut pas être créé : Secret, ConfigMap ou clé introuvable |
| **`RunContainerError`** | Le runtime n'a pas pu lancer le processus (commande introuvable…) |
| **Code de sortie** | Valeur rendue par le processus en s'arrêtant (0 = succès, 128 + n = tué par le signal n) |
| **`FailedScheduling`** | Événement du scheduler : aucun nœud ne convient, avec la raison par nœud |
| **Conteneur éphémère** | Conteneur ajouté à un pod existant pour le déboguer (`kubectl debug`) |
| ***Distroless*** | Image réduite à l'application et ses bibliothèques, sans shell ni outils |
| **EndpointSlice** | Liste des adresses (prêtes ou non) des pods derrière un Service |

---

## Travaux pratiques

> Sur **`cp1`**, en tant que `vagrant`, dans un namespace `tp10` (`kubectl create namespace tp10`), supprimé à la fin. Les manifestes cassés sont dans `~/demos/10/banc/`. Solutions : [Exercices/10_Depannage.md](Exercices/10_Depannage.md).

### TP 1 — Banc de pannes (TP 10.1)

Copiez le banc (`cp -r ~/demos/10/banc ~/tp10`) et appliquez-le (`kubectl apply -f ~/tp10/`). Cinq applications, cinq symptômes ; chaque fichier commence par la plainte de l'utilisateur. Pour chacune :

1. Identifiez l'**étape** qui échoue (placement, image, configuration, application, réseau) et la **commande** qui le montre.
2. Corrigez le **fichier** (pas l'objet dans le cluster), réappliquez, et prouvez que l'application fonctionne : pod prêt, réponse HTTP, journal attendu.

| Fichier | Plainte |
|---|---|
| `1-vitrine.yaml` | Le site vitrine ne démarre pas |
| `2-annuaire.yaml` | L'annuaire tourne, mais personne ne peut le joindre par son Service |
| `3-rapports.yaml` | Le générateur de rapports reste bloqué au démarrage |
| `4-calcul.yaml` | Le service de calcul ne trouve pas de place dans le cluster |
| `5-portail.yaml` | Le portail redémarre sans arrêt, et son adresse publique (`http://portail.192.168.56.121.nip.io/`) ne répond pas (deux problèmes) |

### TP 2 — Une image sans shell

1. Lancez un pod `cgr.dev/chainguard/nginx:latest`. Essayez `kubectl exec … -- sh`. Que se passe-t-il ?
2. Avec un conteneur éphémère `busybox:1.37`, affichez les processus de nginx. Sous quel UID tourne-t-il ? Sur quel port écoute-t-il (`netstat -tln`) ?
3. Retrouvez le conteneur éphémère dans `kubectl get pod … -o yaml`. Peut-on le supprimer ?

### TP 3 — Le client de test

1. Depuis un pod `busybox:1.37` temporaire (`--rm -it`), interrogez le Service `annuaire` du TP 1 par son nom court, puis par son nom complet (`annuaire.tp10.svc.cluster.local`). Que contient `/etc/resolv.conf` ?
2. Remettez la panne du Service (`tier: back-end`). Que répond `wget` ? Et avec un mauvais `targetPort` ? Notez les deux messages : ce sont vos repères.

### Exercice d'application

> **[Boutique en panne](exercices/10_Depannage/boutique/README.md)** : la boutique a été « livrée » avec plusieurs erreurs ; à vous de la remettre en service avec la méthode du chapitre, et de rédiger le compte rendu d'incident. Corrigé : [exercices/solutions/10_Depannage/boutique/](exercices/solutions/10_Depannage/boutique/README.md).

---

➡️ **Chapitre suivant** : [11. De Docker à Kubernetes, et au-delà](11_DeDockerAKubernetes.md)
