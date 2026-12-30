"""Pruebas de integración del servidor HTTP y carga de fichas desde archivos."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from src.input_loader import InputFileError, load_vendors_from_file
from src.server import MAX_BODY_BYTES, create_server

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _http_request(url: str, *, method: str = "GET", payload: dict | None = None) -> tuple[int, dict | str]:
    headers: dict[str, str] = {}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
            return resp.status, json.loads(raw) if "application/json" in ctype else raw
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


class TestVendorInputLoader(unittest.TestCase):
    def test_load_txt_and_json_examples(self) -> None:
        single = load_vendors_from_file(DATA_DIR / "ejemplo_proveedor.txt")
        self.assertEqual(len(single), 1)
        batch = load_vendors_from_file(DATA_DIR / "ejemplo_proveedores.json")
        self.assertEqual(len(batch), 2)
        self.assertEqual(batch[0].vendor_name, "NubeSegura Chile SpA")

    def test_rejects_bad_extension(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".bin") as tmp:
            with self.assertRaises(InputFileError):
                load_vendors_from_file(tmp.name)


class TestCrewHTTPServer(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["CREW_QUIET_LOGS"] = "1"
        self.server = create_server(host="127.0.0.1", port=0)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_serves_ui_and_health(self) -> None:
        status, html = _http_request(f"{self.base_url}/")
        self.assertEqual(status, 200)
        self.assertIn("AgenteCreaAI", html)

        h_status, health = _http_request(f"{self.base_url}/api/health")
        self.assertEqual(h_status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(len(health["agents"]), 4)

    def test_kickoff_single_and_batch_and_errors(self) -> None:
        status, data = _http_request(
            f"{self.base_url}/api/kickoff",
            method="POST",
            payload={
                "case_id": "WEB-TPRM-1",
                "vendor_name": "Agencia Test",
                "description": "Agencia en Chile que maneja datos personales y usa subcontratistas sin ISO 27001.",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["result"]["verdict"], "APROBADO_CON_CONDICIONES")
        self.assertEqual(len(data["result"]["tasks"]), 4)

        b_status, b_data = _http_request(
            f"{self.base_url}/api/kickoff",
            method="POST",
            payload={
                "vendors": [
                    {"vendor_name": "A", "description": "Proveedor SaaS Chile con ISO 27001 y contrato marco formal."},
                    {"vendor_name": "B", "description": "Proveedor en Islas Caimán que pide pago en efectivo sin contrato formal."},
                ]
            },
        )
        self.assertEqual(b_status, 200)
        self.assertEqual(b_data["count"], 2)
        self.assertEqual(b_data["results"][0]["verdict"], "APROBADO")
        self.assertEqual(b_data["results"][1]["verdict"], "ESCALAR_A_COMITE")

        bad_status, _ = _http_request(
            f"{self.base_url}/api/kickoff",
            method="POST",
            payload={"description": "   "},
        )
        self.assertEqual(bad_status, 400)

        big_status, _ = _http_request(
            f"{self.base_url}/api/kickoff",
            method="POST",
            payload={"description": "x" * (MAX_BODY_BYTES + 200)},
        )
        self.assertEqual(big_status, 413)


if __name__ == "__main__":
    unittest.main()
