"""Local API for the React dashboard."""

import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 8765
MAX_LOG_LINES = 400
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5-coder:1.5b"
OLLAMA_STATUS_TTL = 5

STEP_DEFINITIONS = [
    {
        "id": "generate",
        "title": "Générer les scénarios",
        "description": "L’IA lit le code métier et propose des cas de test structurés en JSON.",
        "explanation": "On transforme le comportement attendu en scénarios vérifiables. Cette étape est facultative : les spécifications existantes peuvent être réutilisées.",
        "command": [sys.executable, "-u", "ai/generate.py"],
        "optional": True,
    },
    {
        "id": "export",
        "title": "Préparer les tests",
        "description": "Les scénarios JSON valides sont convertis en fonctions pytest.",
        "explanation": "L’exporteur produit du code de test déterministe et contrôle chaque spécification avant de l’utiliser.",
        "command": [sys.executable, "-u", "ai/export_tests.py"],
    },
    {
        "id": "tests",
        "title": "Exécuter les tests",
        "description": "La suite générée et les tests du projet vérifient le comportement de la commande.",
        "explanation": "Les tests simulent la passerelle de paiement pour vérifier les paiements acceptés, refusés et les erreurs, sans appeler de vrai service de paiement.",
        "command": [sys.executable, "-u", "-m", "pytest", "-q"],
    },
    {
        "id": "evaluate",
        "title": "Mesurer la qualité",
        "description": "L’évaluation mesure la stabilité, les défauts détectés et les limites observées.",
        "explanation": "Le projet répète les suites et injecte des défauts contrôlés dans une copie temporaire du code pour mesurer si les tests les détectent.",
        "command": [sys.executable, "-u", "eval/evaluate.py"],
    },
]

_lock = threading.Lock()
_ollama_status_lock = threading.Lock()
_ollama_status_cache = {"checked_at": 0.0, "result": None}
_state = {
    "running": False,
    "current_step_id": None,
    "steps": [],
    "logs": [],
    "started_at": None,
    "completed_at": None,
    "error": None,
    "generate_ai": False,
}


def _snapshot():
    with _lock:
        return json.loads(json.dumps(_state))


def _append_log(message, level="info"):
    with _lock:
        _state["logs"].append({
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "message": message.rstrip(),
            "level": level,
        })
        _state["logs"] = _state["logs"][-MAX_LOG_LINES:]


def _update_step(step_id, status):
    with _lock:
        for step in _state["steps"]:
            if step["id"] == step_id:
                step["status"] = status
                break


def _run_pipeline(generate_ai):
    steps = []
    for definition in STEP_DEFINITIONS:
        if definition.get("optional") and not generate_ai:
            steps.append({key: value for key, value in definition.items()
                          if key not in ("command", "optional")} | {"status": "skipped"})
        else:
            steps.append({key: value for key, value in definition.items()
                          if key not in ("command", "optional")} | {"status": "pending"})

    with _lock:
        _state.update({
            "running": True,
            "current_step_id": None,
            "steps": steps,
            "logs": [],
            "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "completed_at": None,
            "error": None,
            "generate_ai": generate_ai,
        })

    _append_log("Démarrage du parcours d’évaluation.", "info")
    try:
        for definition in STEP_DEFINITIONS:
            if definition.get("optional") and not generate_ai:
                _append_log("Spécifications JSON existantes sélectionnées : aucune requête IA ne sera envoyée.", "info")
                continue

            step_id = definition["id"]
            _update_step(step_id, "running")
            with _lock:
                _state["current_step_id"] = step_id
            _append_log(definition["explanation"], "explanation")
            _append_log("$ " + " ".join(definition["command"]), "command")

            process = subprocess.Popen(
                definition["command"],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            if process.stdout is not None:
                for line in process.stdout:
                    _append_log(line, "output")
            return_code = process.wait()
            if return_code != 0:
                _update_step(step_id, "failed")
                raise RuntimeError(
                    f"« {definition['title']} » s’est terminé avec le code {return_code}."
                )
            _update_step(step_id, "completed")
            _append_log(f"Étape terminée : {definition['title']}.", "success")

        _append_log("Parcours terminé. Les rapports sont disponibles dans reports/.", "success")
    except Exception as exc:
        with _lock:
            _state["error"] = str(exc)
        _append_log(f"Exécution interrompue : {exc}", "error")
    finally:
        with _lock:
            _state["running"] = False
            _state["current_step_id"] = None
            _state["completed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")


def _setting(name, default):
    value = os.environ.get(name)
    if value and value.strip():
        return value.strip()
    dotenv = ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() == name:
                return value.strip().strip('"').strip("'") or default
    return default


def _ollama_status():
    now = time.monotonic()
    with _ollama_status_lock:
        if (now - _ollama_status_cache["checked_at"] < OLLAMA_STATUS_TTL
                and _ollama_status_cache["result"] is not None):
            return dict(_ollama_status_cache["result"])

        host = _setting("OLLAMA_HOST", DEFAULT_OLLAMA_HOST).rstrip("/")
        model = _setting("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        try:
            with urlopen(f"{host}/api/tags", timeout=1.5) as response:
                payload = json.load(response)
            if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
                raise ValueError("Ollama returned an invalid model list.")
            model_names = [
                item.get("name") for item in payload["models"]
                if isinstance(item, dict) and isinstance(item.get("name"), str)
            ]
            available = model in model_names
            result = {
                "ai_available": available,
                "ollama_model": model,
                "ai_message": (
                    f"Ollama est prêt avec {model}."
                    if available else
                    f"Modèle {model} absent. Téléchargez-le avec « ollama pull {model} »."
                ),
            }
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            result = {
                "ai_available": False,
                "ollama_model": model,
                "ai_message": (
                    f"Ollama est inaccessible sur {host} ({exc}). "
                    "Démarrez Ollama et vérifiez OLLAMA_HOST."
                ),
            }

        _ollama_status_cache.update(checked_at=now, result=result)
        return dict(result)


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/status":
            self._send_json(200, {
                **_snapshot(),
                **_ollama_status(),
                "report_available": (ROOT / "reports" / "evaluation.json").exists(),
            })
        elif path == "/api/report":
            report_path = ROOT / "reports" / "evaluation.json"
            if not report_path.exists():
                self._send_json(404, {"error": "Aucun rapport d’évaluation n’est disponible."})
                return
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                self._send_json(500, {"error": f"Lecture du rapport impossible : {exc}"})
                return
            self._send_json(200, report)
        else:
            self._send_json(404, {"error": "Route inconnue."})

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            self._send_json(404, {"error": "Route inconnue."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1024:
                self._send_json(413, {"error": "Requête trop volumineuse."})
                return
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"error": "Corps JSON invalide."})
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("generate_ai", False), bool):
            self._send_json(400, {"error": "Le champ generate_ai doit être booléen."})
            return
        generate_ai = payload.get("generate_ai", False)
        if generate_ai:
            ollama = _ollama_status()
            if not ollama["ai_available"]:
                self._send_json(400, {"error": ollama["ai_message"]})
                return
        with _lock:
            if _state["running"]:
                self._send_json(409, {"error": "Une exécution est déjà en cours."})
                return
            thread = threading.Thread(target=_run_pipeline, args=(generate_ai,), daemon=True)
            thread.start()
        self._send_json(202, {"accepted": True})

    def log_message(self, _format, *_args):
        return


if __name__ == "__main__":
    print(f"Dashboard API disponible sur http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), DashboardHandler).serve_forever()
