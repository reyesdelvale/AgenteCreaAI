"""Micro-servicio HTTP y servidor de interfaz web para AgenteCreaAI (Crew TPRM).

Expone:
- GET  /             -> Interfaz web interactiva (web/index.html)
- GET  /api/health   -> Estado del servicio y lista de agentes del Crew
- POST /api/kickoff  -> Ejecuta el Crew de 4 agentes sobre 1 proveedor o lote JSON
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .input_loader import MAX_BATCH_VENDORS
from .llm_client import LLMConfigurationError, LLMRequestError, load_dotenv
from .tprm_agents import build_tprm_crew
from .workflow import DEFAULT_CATALOG_PATH, run_tprm_crew

MAX_BODY_BYTES = 64 * 1024
WEB_INDEX_PATH = Path(__file__).resolve().parent.parent / "web" / "index.html"


def make_handler(
    *,
    catalog_path: Path | str = DEFAULT_CATALOG_PATH,
    default_mode: str = "local",
    index_path: Path = WEB_INDEX_PATH,
) -> type[BaseHTTPRequestHandler]:
    crew_meta = build_tprm_crew(catalog_path)
    agents_summary = [agent.to_dict() for agent in crew_meta.agents]

    class CrewRequestHandler(BaseHTTPRequestHandler):
        server_version = "AgenteCreaAIHTTP/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if os.environ.get("CREW_QUIET_LOGS") == "1":
                return
            super().log_message(format, *args)

        def _send_security_headers(self, *, is_html: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            if is_html:
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data:;",
                )

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_security_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html_bytes: bytes) -> None:
            self.send_response(HTTPStatus.OK)
            self._send_security_headers(is_html=True)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in {"/", "/index.html"}:
                if not index_path.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Interfaz web no encontrada."})
                    return
                self._send_html(index_path.read_bytes())
                return

            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "service": "agentecreaai-tprm-crew",
                        "default_mode": default_mode,
                        "agents": agents_summary,
                    },
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta no encontrada."})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path != "/api/kickoff":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta no encontrada."})
                return

            raw_length = self.headers.get("Content-Length")
            if raw_length is None:
                self._send_json(HTTPStatus.LENGTH_REQUIRED, {"error": "Falta cabecera Content-Length."})
                return
            try:
                content_length = int(raw_length)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content-Length inválido."})
                return

            if content_length <= 0:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El cuerpo de la solicitud está vacío."})
                return
            if content_length > MAX_BODY_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": f"El payload supera el límite de {MAX_BODY_BYTES} bytes."},
                )
                return

            try:
                payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El cuerpo debe ser JSON UTF-8 válido."})
                return

            if not isinstance(payload, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El JSON raíz debe ser un objeto."})
                return

            mode = str(payload.get("mode") or default_mode).strip()
            if mode not in {"local", "llm"}:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "mode debe ser 'local' o 'llm'."})
                return

            if "vendors" in payload:
                raw_vendors = payload["vendors"]
                if not isinstance(raw_vendors, list) or not raw_vendors:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'vendors' debe ser una lista no vacía."})
                    return
                if len(raw_vendors) > MAX_BATCH_VENDORS:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": f"Máximo {MAX_BATCH_VENDORS} proveedores por lote."},
                    )
                    return

                results = []
                for idx, item in enumerate(raw_vendors, start=1):
                    if not isinstance(item, dict):
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"El proveedor #{idx} debe ser un objeto."})
                        return
                    desc = item.get("description") or item.get("ficha") or item.get("query")
                    if not isinstance(desc, str) or not desc.strip():
                        self._send_json(
                            HTTPStatus.BAD_REQUEST,
                            {"error": f"El proveedor #{idx} requiere 'description' no vacío."},
                        )
                        return
                    v_name = str(item.get("vendor_name") or item.get("proveedor") or f"Proveedor #{idx}").strip()[:80]
                    c_id = str(item.get("case_id") or f"TPRM-BATCH-{idx}").strip()[:64]
                    try:
                        res = run_tprm_crew(v_name, desc.strip(), case_id=c_id, mode=mode, catalog_path=catalog_path)
                    except (LLMConfigurationError, LLMRequestError) as exc:
                        self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                        return
                    results.append(res.to_dict())

                self._send_json(HTTPStatus.OK, {"count": len(results), "results": results})
                return

            desc = payload.get("description") or payload.get("ficha") or payload.get("query")
            if not isinstance(desc, str) or not desc.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Debes enviar antecedentes del proveedor en el campo 'description'."},
                )
                return

            v_name = str(payload.get("vendor_name") or "Proveedor Evaluado").strip()[:80] or "Proveedor Evaluado"
            c_id = str(payload.get("case_id") or "TPRM-WEB-001").strip()[:64] or "TPRM-WEB-001"
            try:
                res = run_tprm_crew(v_name, desc.strip(), case_id=c_id, mode=mode, catalog_path=catalog_path)
            except (LLMConfigurationError, LLMRequestError) as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.OK, {"result": res.to_dict()})

    return CrewRequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8089,
    *,
    catalog_path: Path | str = DEFAULT_CATALOG_PATH,
    default_mode: str = "local",
) -> ThreadingHTTPServer:
    handler = make_handler(catalog_path=catalog_path, default_mode=default_mode)
    return ThreadingHTTPServer((host, port), handler)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m src.server",
        description="Levanta la interfaz web y servicio HTTP de AgenteCreaAI (Crew TPRM).",
    )
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"), help="Host local (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8089")), help="Puerto HTTP (default: 8089).")
    parser.add_argument("--mode", choices=["local", "llm"], default=None, help="Modo por defecto (local o llm).")
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    mode = args.mode or os.environ.get("AGENT_MODE", "local")

    server = create_server(host=args.host, port=args.port, default_mode=mode)
    actual_port = server.server_address[1]
    print(f"AgenteCreaAI (Crew TPRM) activo en http://{args.host}:{actual_port}")
    print(f"Modo por defecto: {mode}")
    print("Presiona Ctrl+C para detener el servidor.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
