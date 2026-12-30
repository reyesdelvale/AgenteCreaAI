"""Definición de los 4 agentes especializados del Crew de Debida Diligencia (TPRM).

Agentes:
1. Investigador Due Diligence: sanea PII, extrae perfil y detecta señales reales.
2. Analista de Riesgo TPRM: calcula scoring ponderado (0-100) en 4 dimensiones y asigna controles/cláusulas.
3. Redactor de Dictamen: genera Informe Ejecutivo en Markdown (modo local o LLM opcional).
4. Auditor QA Compliance: valida cobertura 100% riesgo<->control, ausencia de PII/secretos y emite veredicto.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable

from .crew_engine import Agent, Crew, CrewContext, Task
from .llm_client import OpenAICompatibleClient

MAX_INPUT_CHARS = 3000

DIMENSION_CAPS: dict[str, int] = {
    "aml_integridad": 35,
    "jurisdiccion": 20,
    "privacidad_seguridad": 25,
    "operacion_terceros": 20,
}

PII_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTADO]"),
    ("rut_dni", re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[0-9Kk]\b"), "[RUT_REDACTADO]"),
    ("tarjeta_cuenta", re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[CUENTA_REDACTADA]"),
)

SECRET_LEAK_REGEX = re.compile(r"(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")

KNOWN_COUNTRIES: tuple[tuple[str, str], ...] = (
    ("islas caiman", "Islas Caimán"),
    ("islas virgenes", "Islas Vírgenes"),
    ("panama", "Panamá"),
    ("belice", "Belice"),
    ("seychelles", "Seychelles"),
    ("chile", "Chile"),
    ("colombia", "Colombia"),
    ("mexico", "México"),
    ("peru", "Perú"),
    ("argentina", "Argentina"),
    ("espana", "España"),
    ("estados unidos", "Estados Unidos"),
    ("eeuu", "Estados Unidos"),
)

DISCLAIMER = (
    "Este informe es una evaluación preliminar automatizada de apoyo a TPRM/Compliance; "
    "no reemplaza el dictamen legal ni la aprobación formal del Comité de Riesgo o Cumplimiento."
)


def normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip()


def redact_pii(text: str) -> tuple[str, list[str]]:
    redacted = text
    detected: list[str] = []
    for label, pattern, replacement in PII_PATTERNS:
        if pattern.search(redacted):
            detected.append(label)
            redacted = pattern.sub(replacement, redacted)
    return redacted, detected


def load_tprm_catalog(path: Path | str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _detect_jurisdiction(normalized: str) -> str:
    for key, label in KNOWN_COUNTRIES:
        if key in normalized:
            return label
    if "offshore" in normalized or "paraiso fiscal" in normalized:
        return "Jurisdicción offshore / alto riesgo"
    return "No especificada (revisar en KYC/KYB)"


def _infer_service_scope(normalized: str) -> str:
    if re.search(r"\b(marketing|campana|agencia|crm|publicidad)\b", normalized):
        return "Marketing / Gestión de clientes"
    if re.search(r"\b(logistica|transporte|importacion|maquinaria|repuestos)\b", normalized):
        return "Logística / Suministro operacional"
    if re.search(r"\b(software|saas|nube|cloud|ti|desarrollo|servidor)\b", normalized):
        return "Tecnología / SaaS / Infraestructura"
    if re.search(r"\b(consultor\w*|asesor\w*|auditor\w*|legal)\b", normalized):
        return "Servicios profesionales / Consultoría"
    return "Servicios generales / Por confirmar"


def build_tprm_crew(
    catalog_path: Path | str,
    *,
    llm_client_factory: Callable[[], OpenAICompatibleClient] | None = None,
) -> Crew:
    """Construye el equipo de 4 agentes especializados en Debida Diligencia (TPRM)."""
    catalog = load_tprm_catalog(catalog_path)
    signals_catalog: list[dict[str, Any]] = catalog["risk_signals"]
    clauses_catalog: dict[str, dict[str, str]] = catalog["clauses"]
    elevated_jurisdictions: list[str] = catalog["elevated_risk_jurisdictions"]

    investigator = Agent(
        id="investigator",
        name="Agente Investigador Due Diligence",
        role="Especialista en Investigación de Terceros",
        goal="Saneamiento de PII, extracción del perfil del proveedor y detección objetiva de señales de alerta.",
        backstory="Recopila y estructura los hechos clave de una contraparte antes de su evaluación formal.",
        tools=("pii_redactor", "profile_extractor", "signal_scanner"),
    )

    risk_analyst = Agent(
        id="risk_analyst",
        name="Agente Analista de Riesgo TPRM",
        role="Analista Cuantitativo de Riesgo de Terceros",
        goal="Calcular el score ponderado (0-100) en 4 dimensiones y mapear controles y cláusulas obligatorias.",
        backstory="Aplica la metodología corporativa de riesgo de terceros para evitar evaluaciones subjetivas.",
        tools=("weighted_risk_scorer", "control_clause_mapper"),
    )

    report_writer = Agent(
        id="report_writer",
        name="Agente Redactor de Dictamen",
        role="Redactor de Informes Ejecutivos de Compliance",
        goal="Transformar hallazgos y controles en un Informe Ejecutivo de Debida Diligencia listo para comité.",
        backstory="Sintetiza evidencia técnica en documentación auditable, clara y accionable.",
        tools=("markdown_report_builder", "optional_llm_adapter"),
    )

    qa_auditor = Agent(
        id="qa_auditor",
        name="Agente Auditor QA Compliance",
        role="Auditor de Calidad y Gobierno de Riesgo",
        goal="Verificar trazabilidad 100% entre hallazgos, controles y cláusulas, y emitir el veredicto final.",
        backstory="Asegura que ningún tercero de riesgo alto pase sin escalamiento humano a Comité.",
        tools=("coverage_verifier", "privacy_secret_gate", "verdict_engine"),
    )

    # --- Handlers reales de cada tarea ---
    def handle_investigation(ctx: CrewContext) -> tuple[str, dict[str, Any]]:
        bounded = (ctx.raw_input or "").strip()[:MAX_INPUT_CHARS]
        redacted, pii_found = redact_pii(bounded)
        normalized = normalize_text(redacted)

        jurisdiction = _detect_jurisdiction(normalized)
        is_elevated_jur = any(j in normalized for j in elevated_jurisdictions)
        service_scope = _infer_service_scope(normalized)

        no_personal_data = bool(
            re.search(r"\b(sin datos personales|no accede a datos|no trata datos|no maneja datos)\b", normalized)
        )

        matched_signals: list[dict[str, Any]] = []
        for sig in signals_catalog:
            if sig["id"] == "SIG-PRIV-DATA" and no_personal_data:
                continue
            matched_terms = [
                pat for pat in sig["patterns"] if re.search(r"\b" + re.escape(pat), normalized)
            ]
            if matched_terms:
                matched_signals.append(
                    {
                        "id": sig["id"],
                        "dimension": sig["dimension"],
                        "points": int(sig["points"]),
                        "label": sig["label"],
                        "matched_terms": matched_terms,
                        "control": sig["control"],
                        "clause_id": sig["clause_id"],
                    }
                )

        # Detección de factores mitigantes explícitos (respetando negaciones "sin / no ...")
        mitigants: list[str] = []
        has_cert_mention = bool(re.search(r"\b(iso\s*27001|soc\s*2)\b", normalized))
        lacks_cert = bool(
            re.search(r"\b(sin|no\s+(?:acredita|cuenta con|tiene|posee))\s+(?:certificacion\s+)?(iso\s*27001|soc\s*2)\b", normalized)
        )
        if has_cert_mention and not lacks_cert:
            mitigants.append("Acredita certificación de seguridad (ISO 27001 / SOC 2).")

        has_contract_mention = bool(re.search(r"\bcontrato\s+(?:marco|formal)\b", normalized))
        lacks_contract = bool(re.search(r"\b(sin|no\s+tiene)\s+contrato\b", normalized))
        if has_contract_mention and not lacks_contract:
            mitigants.append("Cuenta con contrato marco formal.")

        if no_personal_data:
            mitigants.append("Sin acceso a datos personales de clientes.")

        output = {
            "vendor_name": ctx.vendor_name,
            "redacted_input": redacted,
            "pii_detected": pii_found,
            "jurisdiction": jurisdiction,
            "elevated_jurisdiction": is_elevated_jur,
            "service_scope": service_scope,
            "signals_detected": matched_signals,
            "mitigants": mitigants,
        }
        summary = (
            f"Perfil extraído ({service_scope} · {jurisdiction}); "
            f"{len(matched_signals)} señal(es) detectada(s); "
            f"PII enmascarado: {', '.join(pii_found) if pii_found else 'ninguno'}."
        )
        return summary, output

    def handle_risk_analysis(ctx: CrewContext) -> tuple[str, dict[str, Any]]:
        inv = ctx.artifacts["investigation"]
        signals: list[dict[str, Any]] = inv["signals_detected"]

        raw_dims: dict[str, int] = {dim: 0 for dim in DIMENSION_CAPS}
        for sig in signals:
            dim = sig["dimension"]
            if dim in raw_dims:
                raw_dims[dim] += int(sig["points"])

        # Tope por dimensión para que el score final esté acotado entre 0 y 100
        dimension_scores = {
            dim: min(DIMENSION_CAPS[dim], val) for dim, val in raw_dims.items()
        }
        total_score = sum(dimension_scores.values())

        # Descuento moderado solo si hay mitigantes acreditados y no existen alertas graves de sanciones/efectivo
        severe_ids = {"SIG-SANCTIONS", "SIG-AML-CASH", "SIG-ETH-COI"}
        has_severe = any(sig["id"] in severe_ids for sig in signals)
        if inv["mitigants"] and not has_severe and total_score > 0:
            total_score = max(0, total_score - min(8, len(inv["mitigants"]) * 4))

        if total_score >= 75 or any(sig["id"] == "SIG-SANCTIONS" for sig in signals):
            risk_level = "critico"
        elif total_score >= 50:
            risk_level = "alto"
        elif total_score >= 25:
            risk_level = "medio"
        else:
            risk_level = "bajo"

        controls: list[dict[str, str]] = []
        seen_controls: set[str] = set()
        clause_ids: list[str] = []
        for sig in signals:
            if sig["control"] not in seen_controls:
                seen_controls.add(sig["control"])
                controls.append({"signal_id": sig["id"], "control": sig["control"]})
            if sig["clause_id"] not in clause_ids:
                clause_ids.append(sig["clause_id"])

        # Si no hubo alertas, igual recomendamos control base de alta estándar
        if not controls:
            controls.append(
                {
                    "signal_id": "BASE-KYC",
                    "control": "Mantener verificación documental básica (RUT tributario, vigencia societaria y cuenta corporativa).",
                }
            )
            clause_ids.append("CL-SLA")

        clauses = [
            {
                "id": cid,
                "title": clauses_catalog[cid]["title"],
                "summary": clauses_catalog[cid]["summary"],
            }
            for cid in clause_ids
            if cid in clauses_catalog
        ]

        output = {
            "risk_score": total_score,
            "risk_level": risk_level,
            "dimension_scores": dimension_scores,
            "dimension_caps": dict(DIMENSION_CAPS),
            "required_controls": controls,
            "recommended_clauses": clauses,
            "signal_count": len(signals),
        }
        summary = (
            f"Score TPRM calculado: {total_score}/100 (nivel: {risk_level.upper()}) · "
            f"{len(controls)} control(es) y {len(clauses)} cláusula(s) asignada(s)."
        )
        return summary, output

    def handle_report_writing(ctx: CrewContext) -> tuple[str, dict[str, Any]]:
        inv = ctx.artifacts["investigation"]
        risk = ctx.artifacts["risk_analysis"]

        if ctx.mode == "llm":
            factory = llm_client_factory or OpenAICompatibleClient.from_env
            client = factory()
            system_prompt = (
                "Eres un redactor de Compliance TPRM. Genera un Informe Ejecutivo de Debida Diligencia "
                "en Markdown con las secciones: '# Informe de Debida Diligencia (TPRM)', '## 1. Resumen Ejecutivo', "
                "'## 2. Hallazgos y Scoring de Riesgo', '## 3. Controles Obligatorios', '## 4. Cláusulas Contractuales'. "
                "Usa únicamente los datos entregados y cierra con el descargo preliminar."
            )
            user_prompt = json.dumps({"investigation": inv, "risk_analysis": risk}, ensure_ascii=False, indent=2)
            markdown = client.complete(system_prompt, user_prompt)
            if "preliminar" not in markdown.lower():
                markdown = f"{markdown}\n\n> {DISCLAIMER}"
            return "Informe Ejecutivo generado vía adaptador LLM con datos saneados.", {"markdown": markdown}

        lines = [
            f"# Informe de Debida Diligencia (TPRM) — {inv['vendor_name']}",
            "",
            "## 1. Resumen Ejecutivo",
            f"- **Caso:** `{ctx.case_id}`",
            f"- **Proveedor / Contraparte:** {inv['vendor_name']}",
            f"- **Rubro estimado:** {inv['service_scope']}",
            f"- **Jurisdicción:** {inv['jurisdiction']}",
            f"- **Score de Riesgo TPRM:** **{risk['risk_score']}/100** (Nivel: **{risk['risk_level'].upper()}**)",
            "",
            "## 2. Hallazgos y Scoring de Riesgo",
            f"- **AML e Integridad:** {risk['dimension_scores']['aml_integridad']}/{DIMENSION_CAPS['aml_integridad']}",
            f"- **Jurisdicción:** {risk['dimension_scores']['jurisdiccion']}/{DIMENSION_CAPS['jurisdiccion']}",
            f"- **Privacidad y Ciberseguridad:** {risk['dimension_scores']['privacidad_seguridad']}/{DIMENSION_CAPS['privacidad_seguridad']}",
            f"- **Operación y Terceros:** {risk['dimension_scores']['operacion_terceros']}/{DIMENSION_CAPS['operacion_terceros']}",
            "",
        ]

        if inv["signals_detected"]:
            lines.append("**Señales de alerta detectadas:**")
            for sig in inv["signals_detected"]:
                lines.append(
                    f"- `[{sig['id']}]` {sig['label']} (+{sig['points']} pts · evidencia: {', '.join(sig['matched_terms'])})"
                )
        else:
            lines.append("- No se detectaron señales de alerta adversas en los antecedentes suministrados.")

        if inv["mitigants"]:
            lines.extend(["", "**Factores mitigantes declarados:**"])
            for mit in inv["mitigants"]:
                lines.append(f"- {mit}")

        lines.extend(["", "## 3. Controles Obligatorios"])
        for ctrl in risk["required_controls"]:
            lines.append(f"- **({ctrl['signal_id']})** {ctrl['control']}")

        lines.extend(["", "## 4. Cláusulas Contractuales Recomendadas"])
        for cl in risk["recommended_clauses"]:
            lines.append(f"- **`{cl['id']}` — {cl['title']}:** {cl['summary']}")

        lines.extend(["", f"> {DISCLAIMER}"])
        markdown = "\n".join(lines)
        summary = f"Informe Markdown estructurado generado ({len(lines)} líneas, 4 secciones verificables)."
        return summary, {"markdown": markdown}

    def handle_qa_audit(ctx: CrewContext) -> tuple[str, dict[str, Any]]:
        inv = ctx.artifacts["investigation"]
        risk = ctx.artifacts["risk_analysis"]
        report_md: str = ctx.artifacts["report"]["markdown"]

        checks: list[dict[str, Any]] = []

        # 1. Secciones obligatorias
        required_sections = (
            "## 1. Resumen Ejecutivo",
            "## 2. Hallazgos y Scoring de Riesgo",
            "## 3. Controles Obligatorios",
            "## 4. Cláusulas Contractuales",
        )
        missing_sections = [sec for sec in required_sections if sec not in report_md]
        checks.append(
            {
                "check": "estructura_informe",
                "passed": not missing_sections,
                "detail": "4 secciones obligatorias presentes" if not missing_sections else f"Faltan: {missing_sections}",
            }
        )

        # 2. Trazabilidad 100% señal -> control y cláusula
        covered_signals = {c["signal_id"] for c in risk["required_controls"]}
        covered_clauses = {c["id"] for c in risk["recommended_clauses"]}
        uncovered = [
            sig["id"]
            for sig in inv["signals_detected"]
            if sig["id"] not in covered_signals or sig["clause_id"] not in covered_clauses
        ]
        checks.append(
            {
                "check": "trazabilidad_riesgo_control",
                "passed": not uncovered,
                "detail": "100% de las señales tienen control y cláusula asignados" if not uncovered else f"Sin cobertura: {uncovered}",
            }
        )

        # 3. Cero PII expuesta y cero secretos en el informe final
        _, pii_in_report = redact_pii(report_md)
        has_secret = bool(SECRET_LEAK_REGEX.search(report_md))
        privacy_ok = (not pii_in_report) and (not has_secret)
        checks.append(
            {
                "check": "privacidad_y_secretos",
                "passed": privacy_ok,
                "detail": "Sin PII expuesta ni secretos en el informe" if privacy_ok else f"Exposición detectada: {pii_in_report}",
            }
        )

        # 4. Presencia de descargo preliminar
        has_disclaimer = "preliminar" in report_md.lower()
        checks.append(
            {
                "check": "descargo_gobierno",
                "passed": has_disclaimer,
                "detail": "Descargo de evaluación preliminar incluido" if has_disclaimer else "Falta descargo preliminar",
            }
        )

        qa_passed = all(c["passed"] for c in checks)
        level = risk["risk_level"]

        if not qa_passed or level in {"alto", "critico"}:
            verdict = "ESCALAR_A_COMITE"
            action = (
                "Escalar expediente a Comité de Compliance / Riesgo de Terceros para debida diligencia reforzada (EDD) "
                "y aprobación formal antes de contratar."
            )
        elif level == "medio":
            verdict = "APROBADO_CON_CONDICIONES"
            action = (
                "Aprobación condicionada a la firma de las cláusulas recomendadas y evidencia de los controles obligatorios."
            )
        else:
            verdict = "APROBADO"
            action = "Habilitado para alta estándar manteniendo los controles documentales básicos."

        output = {
            "qa_passed": qa_passed,
            "verdict": verdict,
            "recommended_action": action,
            "checks": checks,
        }
        summary = f"QA {'APROBADO' if qa_passed else 'CON OBSERVACIONES'} · Veredicto final: {verdict}."
        return summary, output

    tasks = [
        Task(
            id="task-1-investigation",
            title="Investigación y Saneamiento Due Diligence",
            description="Sanea PII, identifica jurisdicción/rubro y extrae señales objetivas de riesgo.",
            expected_output="Perfil estructurado del tercero y lista de señales de alerta.",
            agent=investigator,
            handler=handle_investigation,
            output_key="investigation",
        ),
        Task(
            id="task-2-risk-scoring",
            title="Scoring Ponderado y Mapeo de Controles",
            description="Calcula el score TPRM (0-100) en 4 dimensiones y asigna controles/cláusulas.",
            expected_output="Matriz de score por dimensión, controles obligatorios y cláusulas.",
            agent=risk_analyst,
            handler=handle_risk_analysis,
            output_key="risk_analysis",
        ),
        Task(
            id="task-3-report-drafting",
            title="Redacción de Informe Ejecutivo Markdown",
            description="Consolida hallazgos, score, controles y cláusulas en un informe auditable.",
            expected_output="Informe Ejecutivo de Debida Diligencia en Markdown.",
            agent=report_writer,
            handler=handle_report_writing,
            output_key="report",
        ),
        Task(
            id="task-4-qa-audit",
            title="Auditoría QA y Veredicto de Gobierno",
            description="Valida cobertura 100% riesgo-control, privacidad y emite veredicto final.",
            expected_output="Veredicto (APROBADO / APROBADO_CON_CONDICIONES / ESCALAR_A_COMITE).",
            agent=qa_auditor,
            handler=handle_qa_audit,
            output_key="qa_audit",
        ),
    ]

    return Crew(
        name="TPRM Due Diligence Crew",
        agents=[investigator, risk_analyst, report_writer, qa_auditor],
        tasks=tasks,
    )
