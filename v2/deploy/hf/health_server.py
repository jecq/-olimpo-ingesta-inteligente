from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULT_QUEUES = ("q_intake_realtime", "q_labs_deferred", "q_dead_letter")


def _build_payload() -> dict[str, Any]:
    queues_raw = os.getenv("CELERY_QUEUES", ",".join(DEFAULT_QUEUES))
    queues = [q.strip() for q in queues_raw.split(",") if q.strip()]
    return {
        "status": "ok",
        "service": "olimpo-ingesta-v2-hf-worker",
        "queues": queues or list(DEFAULT_QUEUES),
    }


class WorkerHealthHandler(BaseHTTPRequestHandler):
    """Handler HTTP mínimo para que Hugging Face Spaces mantenga el contenedor Running."""

    def do_GET(self) -> None:
        clean_path = self.path.split("?", 1)[0]
        if clean_path in ("/", "/health"):
            body = json.dumps(_build_payload()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        body = json.dumps({"detail": "Not found"}).encode("utf-8")
        self.send_response(404)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def create_health_server(host: str = "0.0.0.0", port: int = 7860) -> ThreadingHTTPServer:
    """Crea un servidor HTTP de healthcheck en host:port (soporta port=0 en pruebas)."""
    return ThreadingHTTPServer((host, port), WorkerHealthHandler)


def main() -> int:
    port = int(os.getenv("PORT", "7860"))
    server = create_health_server(host="0.0.0.0", port=port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
