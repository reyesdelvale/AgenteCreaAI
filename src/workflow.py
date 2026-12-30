"""Orquestación principal del Crew de Debida Diligencia (TPRM)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from .crew_engine import CrewContext, CrewResult
from .llm_client import OpenAICompatibleClient
from .tprm_agents import build_tprm_crew

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "tprm_catalog.json"


def run_tprm_crew(
    vendor_name: str,
    description: str,
    *,
    case_id: str = "TPRM-001",
    mode: str = "local",
    catalog_path: Path | str = DEFAULT_CATALOG_PATH,
    llm_client_factory: Callable[[], OpenAICompatibleClient] | None = None,
) -> CrewResult:
    """Ejecuta el Crew completo de 4 agentes sobre la ficha de un proveedor."""
    if mode not in {"local", "llm"}:
        raise ValueError("mode debe ser 'local' o 'llm'.")
    if not description or not description.strip():
        raise ValueError("La descripción o ficha del proveedor no puede estar vacía.")

    clean_vendor = (vendor_name or "Proveedor Sin Nombre").strip()[:80] or "Proveedor Sin Nombre"
    crew = build_tprm_crew(catalog_path, llm_client_factory=llm_client_factory)
    context = CrewContext(
        case_id=case_id,
        vendor_name=clean_vendor,
        raw_input=description.strip(),
        mode=mode,
    )
    final_ctx, executions = crew.kickoff(context)

    inv = final_ctx.artifacts["investigation"]
    risk = final_ctx.artifacts["risk_analysis"]
    report = final_ctx.artifacts["report"]
    qa = final_ctx.artifacts["qa_audit"]

    return CrewResult(
        case_id=case_id,
        vendor_name=clean_vendor,
        mode=mode,
        verdict=qa["verdict"],
        risk_score=risk["risk_score"],
        risk_level=risk["risk_level"],
        final_report_markdown=report["markdown"],
        qa_passed=qa["qa_passed"],
        pii_redacted=inv["pii_detected"],
        tasks=executions,
        artifacts=final_ctx.artifacts,
    )
