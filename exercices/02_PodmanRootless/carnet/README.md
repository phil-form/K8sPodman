# Exercice — Carnet (Python)

Technologie : Python 3.13, **bibliothèque standard uniquement** (aucune dépendance à installer)

Carnet est un petit service de prise de notes : une page web avec un formulaire, et une API JSON. Les notes sont enregistrées dans un fichier `notes.json`, dans un **dossier de données** qui doit être **persistant** et **accessible en écriture**. Au démarrage, l'application vérifie qu'elle peut écrire dans ce dossier ; sinon, elle affiche une erreur et s'arrête.

Commande d'exécution : `python app.py`

Port : 8000

Utilisateur d'exécution : l'application **ne doit pas** tourner en root. L'équipe de sécurité impose un utilisateur dédié **`carnet`**, d'**UID 1000** et de **GID 1000**, propriétaire du dossier de données.

Données : dossier `/data` (fichier `notes.json`), à conserver d'un conteneur à l'autre.

Variables d'environnement (facultatives) :

| Variable       | Rôle                              | Valeur par défaut |
|----------------|-----------------------------------|-------------------|
| `PORT`         | Port d'écoute                     | `8000`            |
| `DATA_DIR`     | Dossier des données               | `/data`           |
| `CARNET_TITRE` | Titre affiché sur la page web     | `Carnet`          |

Points d'accès :

| Méthode | URL          | Rôle                                                                       |
|---------|--------------|----------------------------------------------------------------------------|
| GET     | `/`          | Page web (liste des notes et formulaire)                                   |
| GET     | `/api/notes` | Toutes les notes (JSON)                                                    |
| POST    | `/api/notes` | Ajoute une note (`{"texte": "..."}`)                                       |
| GET     | `/api/info`  | Version, nom d'hôte, **UID/GID** du processus, **adresse du client**, état du dossier de données |
| GET     | `/health`    | Contrôle de santé (503 si le dossier de données n'est pas inscriptible)    |

Chaque requête est journalisée sur la sortie standard, avec l'adresse IP du client.

## Contexte

L'équipe de développement vous livre Carnet. Il doit tourner sur `cp1` avec **Podman**, **sans privilèges** (votre compte `vagrant`, jamais `sudo podman`), et être joignable par les autres machines du réseau sur le port **800** de `cp1`. Les notes sont conservées dans `~/carnet-donnees` sur `cp1`, pour pouvoir les sauvegarder facilement.

## Travail demandé

> Image utile : `docker.io/library/python:3.13-slim`. Travaillez dans `~/exercices/02_PodmanRootless/carnet/` sur `cp1`.

1. Écrivez un `Containerfile` qui respecte la fiche technique : l'application tourne sous l'utilisateur `carnet` (UID 1000, GID 1000), le dossier `/data` existe et lui appartient. Construisez l'image `carnet:1.0` **sans `sudo`**.
   - Où l'image est-elle stockée sur l'hôte ? Apparaît-elle dans `sudo podman images` ? Pourquoi ?

2. Créez le dossier `~/carnet-donnees`, puis lancez un conteneur `carnet` qui le monte sur `/data` et publie le port 8000 sur le port 8000 de `cp1` (le port 800 viendra à l'étape 4).
   - Le conteneur s'arrête aussitôt : lisez ses journaux. Pourquoi l'application, qui est pourtant UID 1000 comme `vagrant`, ne peut-elle pas écrire dans **votre** dossier ? Appuyez-vous sur `ls -ln`, `/etc/subuid` et `podman unshare cat /proc/self/uid_map`.

3. Corrigez le problème, **sans** élargir les droits du dossier (`chmod 777` interdit). Trouvez **deux** solutions différentes et mettez-en une en œuvre. Puis :

   ```bash
   curl -s http://localhost:8000/api/info
   curl -s -X POST http://localhost:8000/api/notes -H 'Content-Type: application/json' -d '{"texte": "Première note"}'
   ls -ln ~/carnet-donnees
   ```

   - Quel est, **sur l'hôte**, le propriétaire de `notes.json` ? Est-ce cohérent avec la solution choisie ?
   - Supprimez le conteneur, recréez-le : la note est-elle toujours là ?

4. Publiez maintenant le service sur le port **800** de `cp1`. Que se passe-t-il ? Pourquoi Docker n'aurait-il pas eu ce problème ? Proposez deux solutions, mettez-en une en œuvre, puis testez **depuis `node1`** :

   ```bash
   curl -s http://cp1:800/api/info
   ```

   - Quelle adresse de client l'application affiche-t-elle (champ `client`, et journaux) ? Est-ce l'adresse réelle de `node1` ?

5. Vérifiez de trois façons que l'application ne tourne pas en root : sur l'hôte (`ps`), avec `podman top`, et avec `/api/info`. Donnez, pour chacune, l'UID affiché et expliquez les différences.

6. Sans démon, qui surveille le conteneur ? Trouvez le processus parent de l'application sur l'hôte. Déconnectez-vous de `cp1`, reconnectez-vous : le conteneur tourne-t-il encore ? Pourquoi (indice : `loginctl show-user vagrant -p Linger`) ?

Bonus :

- **Durcissement** : relancez Carnet avec `--cap-drop all`, `--read-only` et `--security-opt no-new-privileges`. Fonctionne-t-il toujours ? Pourquoi n'a-t-il besoin d'aucune *capability* ?
- **API** : activez le socket de Podman (`systemctl --user start podman.socket`) et, avec `curl --unix-socket`, obtenez la liste des conteneurs et l'état de `carnet` par l'API compatible Docker.
- **Comparaison** : quel serait, sur l'hôte, le propriétaire de `notes.json` si Carnet tournait avec `sudo podman` (rootful) et la même image ? Qu'est-ce que cela change en cas d'évasion du conteneur ?
