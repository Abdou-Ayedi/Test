import io
import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dashboard.server import DashboardHandler
import dashboard.server as dashboard_server


def test_run_rejects_non_boolean_generation_option():
    server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/run",
            data=b'{"generate_ai":"yes"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(request)
        except HTTPError as error:
            response = json.loads(error.read())
            assert error.code == 400
            assert "booléen" in response["error"]
        else:
            raise AssertionError("Invalid run options should be rejected.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_ollama_status_reports_configured_model(monkeypatch):
    response = json.dumps({"models": [{"name": "qwen2.5-coder:1.5b"}]}).encode("utf-8")
    monkeypatch.setenv("OLLAMA_HOST", "http://ollama.test")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5-coder:1.5b")
    monkeypatch.setattr(dashboard_server, "urlopen", lambda *_args, **_kwargs: io.BytesIO(response))
    monkeypatch.setitem(dashboard_server._ollama_status_cache, "checked_at", 0.0)
    monkeypatch.setitem(dashboard_server._ollama_status_cache, "result", None)

    status = dashboard_server._ollama_status()

    assert status["ai_available"] is True
    assert status["ollama_model"] == "qwen2.5-coder:1.5b"


def test_run_requires_ollama_when_generation_is_requested(monkeypatch):
    monkeypatch.setattr(dashboard_server, "_ollama_status", lambda: {
        "ai_available": False,
        "ai_message": "Ollama est inaccessible.",
        "ollama_model": "qwen2.5-coder:1.5b",
    })
    server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/run",
            data=b'{"generate_ai":true}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(request)
        except HTTPError as error:
            response = json.loads(error.read())
            assert error.code == 400
            assert response["error"] == "Ollama est inaccessible."
        else:
            raise AssertionError("Generation must be blocked when Ollama is unavailable.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
