# Arquitectura Técnica — AgenteCreaAI (Crew TPRM)

## 1. Patrón Multi-Agente por Roles (Crew)

A diferencia de un grafo condicional con ciclos, el patrón **Crew** organiza el trabajo en un equipo de especialistas con **Rol, Objetivo, Herramientas y Artefacto de salida (`output_key`)**, pasando contexto explícito (*handoffs*) a través de `CrewContext`.

| Paso | Agente | `output_key` | Herramientas | Artefacto entregado |
| --- | --- | --- | --- | --- |
| 1 | `investigator` | `investigation` | `pii_redactor`, `profile_extractor`, `signal_scanner` | Perfil del proveedor, PII enmascarado, señales y mitigantes |
| 2 | `risk_analyst` | `risk_analysis` | `weighted_risk_scorer`, `control_clause_mapper` | Score 0–100 en 4 dimensiones, controles obligatorios y cláusulas |
| 3 | `report_writer` | `report` | `markdown_report_builder`, `optional_llm_adapter` | Informe Ejecutivo en Markdown listo para comité |
| 4 | `qa_auditor` | `qa_audit` | `coverage_verifier`, `privacy_secret_gate`, `verdict_engine` | Validación de cobertura 100%, privacidad y veredicto final |

## 2. Metodología de Scoring TPRM (0–100)

El puntaje se distribuye en 4 dimensiones con tope individual (`DIMENSION_CAPS`):
- **AML e Integridad**: máx. 35 pts
- **Privacidad y Seguridad**: máx. 25 pts
- **Jurisdicción**: máx. 20 pts
- **Operación y Terceros**: máx. 20 pts

Clasificación y regla de gobierno:
- `0 – 24` (`bajo`) → `APROBADO`
- `25 – 49` (`medio`) → `APROBADO_CON_CONDICIONES`
- `50 – 74` (`alto`) → `ESCALAR_A_COMITE`
- `75 – 100` o coincidencia de sanciones (`critico`) → `ESCALAR_A_COMITE`

Si el **Agente Auditor QA** detecta falta de cobertura entre señales y controles/cláusulas o exposición de PII/secretos, el veredicto escala automáticamente a `ESCALAR_A_COMITE`.

## 3. Contrato HTTP (`src/server.py`)

- `GET /` — Sirve `web/index.html` con `Content-Security-Policy`, `X-Content-Type-Options: nosniff` y `X-Frame-Options: DENY`.
- `GET /api/health` — Retorna estado y metadatos de los 4 agentes registrados.
- `POST /api/kickoff` — Recibe JSON (máx. 64 KB) individual (`{"case_id", "vendor_name", "description"}`) o en lote (`{"vendors": [...]}` hasta 20 proveedores) y devuelve `{"result": ...}` o `{"count": N, "results": [...]}`.

## 4. Extensibilidad del Catálogo

Todas las jurisdicciones de riesgo elevado, señales de alerta, puntajes, controles obligatorios y cláusulas viven en `data/tprm_catalog.json` para poder adaptarse a la política TPRM de cualquier organización sin modificar el motor del Crew.
