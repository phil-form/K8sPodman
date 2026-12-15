"""Veilleur : petite application de supervision pour observer un cluster Kubernetes.

Chaque instance dit qui elle est (pod, nœud, adresse), depuis quand elle tourne
et combien de requêtes elle a servies. Bibliothèque standard Python uniquement.
"""
import json
import os
import signal
import socket
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.0.0"
PORT = int(os.environ.get("PORT", "8080"))
MESSAGE = os.environ.get("MESSAGE", "Tout va bien.")
DEMARRAGE = datetime.now(timezone.utc)
requetes = 0


def journal(texte):
    """Écrit une ligne horodatée sur la sortie standard (lue par kubectl logs)."""
    print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {texte}", flush=True)


def infos(client):
    """Ce que l'instance sait d'elle-même."""
    return {
        "application": "veilleur",
        "version": VERSION,
        "message": MESSAGE,
        "pod": socket.gethostname(),                       # nom d'hôte = nom du pod
        "noeud": os.environ.get("NODE_NAME", "inconnu"),   # fourni par Kubernetes si configuré
        "namespace": os.environ.get("POD_NAMESPACE", "inconnu"),
        "ip": socket.gethostbyname(socket.gethostname()),
        "uid": os.getuid(),
        "demarre_le": DEMARRAGE.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "depuis_secondes": int((datetime.now(timezone.utc) - DEMARRAGE).total_seconds()),
        "requetes": requetes,
        "client": client,
    }


class Gestionnaire(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # journal() remplace le journal par défaut

    def repondre(self, code, contenu, type_contenu="application/json"):
        corps = contenu.encode()
        self.send_response(code)
        self.send_header("Content-Type", type_contenu + "; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        global requetes
        requetes += 1
        client = self.client_address[0]
        journal(f"{client} GET {self.path}")

        if self.path == "/health":
            self.repondre(200, "ok\n", "text/plain")
        elif self.path == "/api/info":
            self.repondre(200, json.dumps(infos(client), ensure_ascii=False) + "\n")
        elif self.path == "/crash":
            # Simule une panne : le processus s'arrête avec le code 1
            self.repondre(500, "Panne simulée : arrêt du processus.\n", "text/plain")
            journal("panne simulée, arrêt (code 1)")
            os._exit(1)
        elif self.path == "/":
            i = infos(client)
            self.repondre(200, f"Veilleur {VERSION} — pod {i['pod']} sur le nœud {i['noeud']} "
                               f"— {i['requetes']} requête(s) — {MESSAGE}\n", "text/plain")
        else:
            self.repondre(404, "introuvable\n", "text/plain")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: (journal("arrêt demandé (SIGTERM)"), sys.exit(0)))
    serveur = ThreadingHTTPServer(("0.0.0.0", PORT), Gestionnaire)
    journal(f"veilleur {VERSION} démarré sur le port {PORT} (pod {socket.gethostname()}, "
            f"nœud {os.environ.get('NODE_NAME', 'inconnu')})")
    serveur.serve_forever()
