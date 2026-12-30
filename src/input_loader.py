"""Carga validada de fichas de proveedores desde archivos (.txt, .md, .json)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

MAX_INPUT_FILE_BYTES = 128 * 1024
MAX_BATCH_VENDORS = 20
SUPPORTED_EXTENSIONS = frozenset({".txt", ".md", ".json"})


class InputFileError(ValueError):
    """Error al leer o validar un archivo de fichas de proveedor."""


@dataclass(frozen=True)
class VendorCase:
    case_id: str
    vendor_name: str
    description: str


def parse_vendor_cases(raw_text: str, *, default_name: str = "Proveedor Sin Nombre", is_json: bool = False) -> list[VendorCase]:
    if not raw_text or not raw_text.strip():
        raise InputFileError("El archivo de entrada está vacío.")

    if not is_json:
        return [
            VendorCase(
                case_id="TPRM-FILE-1",
                vendor_name=default_name[:80],
                description=raw_text.strip(),
            )
        ]

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise InputFileError(f"JSON inválido: {exc.msg}") from exc

    if isinstance(parsed, dict):
        items = [parsed]
    elif isinstance(parsed, list):
        items = parsed
    else:
        raise InputFileError("El JSON debe ser un objeto o una lista de objetos.")

    if not items:
        raise InputFileError("La lista JSON está vacía.")
    if len(items) > MAX_BATCH_VENDORS:
        raise InputFileError(f"Máximo {MAX_BATCH_VENDORS} proveedores por lote.")

    cases: list[VendorCase] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise InputFileError(f"El elemento #{idx} debe ser un objeto JSON.")
        description = item.get("description") or item.get("ficha") or item.get("query") or item.get("text")
        if not isinstance(description, str) or not description.strip():
            raise InputFileError(f"El proveedor #{idx} requiere un campo 'description' no vacío.")
        vendor_name = str(item.get("vendor_name") or item.get("proveedor") or f"Proveedor #{idx}").strip()[:80]
        case_id = str(item.get("case_id") or f"TPRM-BATCH-{idx}").strip()[:64]
        cases.append(VendorCase(case_id=case_id, vendor_name=vendor_name, description=description.strip()))

    return cases


def load_vendors_from_file(path: Path | str) -> list[VendorCase]:
    file_path = Path(path)
    if not file_path.is_file():
        raise InputFileError(f"Archivo no encontrado: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise InputFileError(f"Extensión '{suffix}' no soportada. Usa .txt, .md o .json.")

    if file_path.stat().st_size > MAX_INPUT_FILE_BYTES:
        raise InputFileError(f"El archivo supera el máximo permitido ({MAX_INPUT_FILE_BYTES} bytes).")

    raw = file_path.read_text(encoding="utf-8")
    return parse_vendor_cases(
        raw,
        default_name=file_path.stem.replace("_", " ").title() or "Proveedor Archivo",
        is_json=(suffix == ".json"),
    )
