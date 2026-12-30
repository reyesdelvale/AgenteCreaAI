"""Interfaz CLI para ejecutar el Crew de Debida Diligencia de Proveedores (TPRM)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .crew_engine import CrewResult
from .input_loader import InputFileError, load_vendors_from_file
from .llm_client import load_dotenv
from .workflow import run_tprm_crew

DEMO_VENDORS: list[tuple[str, str, str]] = [
    (
        "TPRM-101",
        "NubeSegura Chile SpA",
        "Proveedor de software SaaS en Chile con certificación ISO 27001 y contrato marco formal. No accede a datos personales de clientes y factura a cuenta corporativa.",
    ),
    (
        "TPRM-102",
        "Impulso Digital Agencia",
        "Agencia de marketing en Chile que solicita acceso a base de clientes con correos (contacto@cliente.cl) y RUT 12.345.678-9, sin certificación ISO 27001 y con uso de subcontratistas externos.",
    ),
    (
        "TPRM-103",
        "Global Offshore Trading Ltd.",
        "Proveedor registrado en Islas Caimán para logística urgente sin contrato formal. Pide pagos en efectivo a cuenta personal y no entrega socios ni beneficiario final.",
    ),
]


def format_crew_report(result: CrewResult) -> str:
    lines = [
        f"=== {result.vendor_name} ({result.case_id}) ===",
        f"Veredicto  : {result.verdict} | Score: {result.risk_score}/100 ({result.risk_level.upper()}) | QA: {'OK' if result.qa_passed else 'OBS'}",
        f"PII oculto : {', '.join(result.pii_redacted) if result.pii_redacted else 'ninguno'}",
        "--- Colaboración del Crew ---",
    ]
    for task in result.tasks:
        lines.append(f"  {task.step}. [{task.agent_name}] ({task.duration_ms}ms) -> {task.summary}")
    lines.extend(["--- Informe Ejecutivo ---", result.final_report_markdown, ""])
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m src.cli",
        description="AgenteCreaAI — Crew Multi-Agente de Debida Diligencia y Riesgo de Terceros (TPRM).",
    )
    parser.add_argument("description", nargs="?", help="Descripción o antecedentes del proveedor a evaluar.")
    parser.add_argument("--vendor", default="Proveedor Evaluado", help="Nombre del proveedor.")
    parser.add_argument("--case-id", default="TPRM-001", help="Identificador del caso.")
    parser.add_argument("--input-file", type=Path, default=None, help="Archivo .txt, .md o .json con ficha(s).")
    parser.add_argument("--output-md", type=Path, default=None, help="Guarda el informe final Markdown en archivo.")
    parser.add_argument("--mode", choices=["local", "llm"], default=None, help="Modo de ejecución (local o llm).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Imprime salida completa en JSON.")
    parser.add_argument("--demo", action="store_true", help="Ejecuta 3 casos demostrativos (Bajo, Medio, Crítico).")
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    mode = args.mode or os.environ.get("AGENT_MODE", "local")

    if args.demo:
        results = [
            run_tprm_crew(name, desc, case_id=cid, mode=mode)
            for cid, name, desc in DEMO_VENDORS
        ]
        if args.as_json:
            print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        else:
            for item in results:
                print(format_crew_report(item))
        return 0

    if args.input_file is not None:
        try:
            cases = load_vendors_from_file(args.input_file)
        except InputFileError as exc:
            parser.error(str(exc))
        results = [
            run_tprm_crew(case.vendor_name, case.description, case_id=case.case_id, mode=mode)
            for case in cases
        ]
        if args.output_md and len(results) == 1:
            args.output_md.parent.mkdir(parents=True, exist_ok=True)
            args.output_md.write_text(results[0].final_report_markdown, encoding="utf-8")
        if args.as_json:
            print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        else:
            for item in results:
                print(format_crew_report(item))
        return 0

    if not args.description:
        parser.error("Proporciona la descripción del proveedor, --input-file o --demo.")

    result = run_tprm_crew(args.vendor, args.description, case_id=args.case_id, mode=mode)
    if args.output_md:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(result.final_report_markdown, encoding="utf-8")

    if args.as_json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_crew_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
