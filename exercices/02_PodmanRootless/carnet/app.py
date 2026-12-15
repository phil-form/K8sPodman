"""Carnet — petit service de prise de notes (Python, bibliothèque standard uniquement).

Les notes sont enregistrées dans un fichier JSON du dossier de données (DATA_DIR).
Au démarrage, l'application vérifie qu'elle peut écrire dans ce dossier et s'arrête
avec un message explicite si ce n'est pas le cas.
"""
import html
import json
import os
import signal
import socket
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
PORT = int(os.environ.get("PORT", "8000"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
TITRE = os.environ.get("CARNET_TITRE", "Carnet")
FICHIER = os.path.join(DATA_DIR, "notes.json")


def journal(message):
    """Écrit une ligne horodatée sur la sortie standard (récupérée par podman logs)."""
    print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {message}", flush=True)


def dossier_inscriptible():
    """Vrai si l'application peut créer un fichier dans DATA_DIR."""
    essai = os.path.join(DATA_DIR, ".ecriture")
    try:
        with open(essai, "w") as f:
            f.write("ok")
        os.remove(essai)
        return True
    except OSError:
        return False


def lire_notes():
    try:
        with open(FICHIER) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def ecrire_notes(notes):
    temporaire = FICHIER + ".tmp"
    with open(temporaire, "w") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)
    os.replace(temporaire, FICHIER)


def client(requete):
    """Adresse du client, sans le préfixe IPv4 « mappé » (::ffff:192.168.56.122)."""
    adresse = requete.client_address[0]
    return adresse[7:] if adresse.startswith("::ffff:") else adresse


class Gestionnaire(BaseHTTPRequestHandler):
    server_version = f"carnet/{VERSION}"

    def log_message(self, format, *args):
        # Une ligne par requête, avec l'adresse du client telle que l'application la voit
        journal(f"{client(self)} {self.command} {self.path} {args[1] if len(args) > 1 else ''}")

    def repondre(self, code, contenu, type_contenu="application/json; charset=utf-8"):
        corps = contenu if isinstance(contenu, bytes) else contenu.encode()
        self.send_response(code)
        self.send_header("Content-Type", type_contenu)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def repondre_json(self, code, objet):
        self.repondre(code, json.dumps(objet, ensure_ascii=False, indent=2) + "\n")

    def do_GET(self):
        if self.path == "/health":
            if dossier_inscriptible():
                self.repondre_json(200, {"status": "ok"})
            else:
                self.repondre_json(503, {"status": "erreur", "detail": f"{DATA_DIR} non inscriptible"})
        elif self.path == "/api/info":
            self.repondre_json(200, {
                "application": "carnet",
                "version": VERSION,
                "hostname": socket.gethostname(),
                "uid": os.getuid(),
                "gid": os.getgid(),
                "client": client(self),
                "data_dir": DATA_DIR,
                "data_dir_inscriptible": dossier_inscriptible(),
                "notes": len(lire_notes()),
            })
        elif self.path == "/api/notes":
            self.repondre_json(200, lire_notes())
        elif self.path == "/":
            lignes = "".join(
                f"<li><small>{html.escape(n['date'])}</small> {html.escape(n['texte'])}</li>"
                for n in reversed(lire_notes())
            )
            page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>{html.escape(TITRE)}</title>
<style>body{{font-family:sans-serif;max-width:40em;margin:2em auto}}small{{color:#888}}</style></head>
<body><h1>{html.escape(TITRE)}</h1>
<form method="post" action="/notes"><input name="texte" size="40" required> <button>Ajouter</button></form>
<ul>{lignes or "<li><em>Aucune note.</em></li>"}</ul>
<p><small>carnet {VERSION} — {html.escape(socket.gethostname())}</small></p></body></html>"""
            self.repondre(200, page, "text/html; charset=utf-8")
        else:
            self.repondre_json(404, {"erreur": "introuvable"})

    def do_POST(self):
        longueur = int(self.headers.get("Content-Length", 0))
        donnees = self.rfile.read(longueur).decode()
        if self.path == "/api/notes":
            try:
                texte = json.loads(donnees)["texte"].strip()
            except (ValueError, KeyError, AttributeError):
                return self.repondre_json(400, {"erreur": 'corps attendu : {"texte": "..."}'})
        elif self.path == "/notes":  # formulaire de la page web
            from urllib.parse import parse_qs
            texte = parse_qs(donnees).get("texte", [""])[0].strip()
        else:
            return self.repondre_json(404, {"erreur": "introuvable"})
        if not texte:
            return self.repondre_json(400, {"erreur": "note vide"})
        notes = lire_notes()
        note = {"id": len(notes) + 1, "texte": texte,
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")}
        notes.append(note)
        ecrire_notes(notes)
        if self.path == "/notes":
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()
        else:
            self.repondre_json(201, note)


class ServeurDoublePile(ThreadingHTTPServer):
    """Écoute en IPv6 et en IPv4 à la fois (« :: » accepte aussi les connexions IPv4)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def serveur_http(port):
    try:
        return ServeurDoublePile(("::", port), Gestionnaire)
    except OSError:  # IPv6 désactivé dans le conteneur : IPv4 seul
        return ThreadingHTTPServer(("0.0.0.0", port), Gestionnaire)


def main():
    journal(f"carnet {VERSION} — uid={os.getuid()} gid={os.getgid()} — données : {DATA_DIR}")
    if not os.path.isdir(DATA_DIR):
        journal(f"ERREUR : le dossier de données {DATA_DIR} n'existe pas")
        sys.exit(1)
    if not dossier_inscriptible():
        journal(f"ERREUR : impossible d'écrire dans {DATA_DIR} (uid={os.getuid()}) — vérifiez les droits du dossier")
        sys.exit(1)
    # PID 1 dans un conteneur : sans gestionnaire explicite, SIGTERM serait ignoré
    signal.signal(signal.SIGTERM, lambda *_: (journal("arrêt demandé (SIGTERM)"), sys.exit(0)))
    journal(f"écoute sur le port {PORT}")
    serveur_http(PORT).serve_forever()


if __name__ == "__main__":
    main()
