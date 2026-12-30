# AgenteCreaAI — Crew Multi-Agente de Debida Diligencia y Riesgo de Terceros (TPRM)

Proyecto demostrativo de **arquitectura multi-agente por roles (patrón CrewAI)** implementado en Python puro (sin dependencias externas obligatorias), donde **4 agentes especializados** colaboran en cadena para evaluar proveedores/terceros, calcular su score ponderado de riesgo, redactar un **Informe Ejecutivo de Debida Diligencia en Markdown** y auditar su calidad antes de emitir un veredicto.

## El Equipo de 4 Agentes (Crew)

```mermaid
flowchart LR
    IN["Ficha Proveedor (Web / Archivo / API)"] --> A1["1. Investigador Due Diligence (PII + Señales)"]
    A1 -->|"Handoff: perfil + señales"| A2["2. Analista de Riesgo TPRM (Score 0-100 + Controles)"]
    A2 -->|"Handoff: matriz + cláusulas"| A3["3. Redactor de Dictamen (Informe Markdown)"]
    A3 -->|"Handoff: borrador informe"| A4["4. Auditor QA Compliance (Cobertura + Veredicto)"]
    A4 --> OUT["Veredicto + Informe Descargable (.md) + JSON"]
```

1. **Agente Investigador Due Diligence**: protege PII sensible (correos, RUT/DNI, cuentas), identifica rubro y jurisdicción y escanea señales objetivas desde [`data/tprm_catalog.json`](data/tprm_catalog.json).
2. **Agente Analista de Riesgo TPRM**: calcula un **scoring ponderado (0–100)** en 4 dimensiones (`AML e Integridad`, `Jurisdicción`, `Privacidad y Seguridad`, `Operación y Terceros`) y asigna controles obligatorios + cláusulas contractuales (`CL-AML`, `CL-DPA`, `CL-ETHICS`, `CL-AUDIT`, `CL-SUB`, `CL-SLA`).
3. **Agente Redactor de Dictamen**: genera un **Informe Ejecutivo de Debida Diligencia** en Markdown (100% determinista en local, o enriquecido con un LLM OpenAI-compatible/Ollama opcional vía `.env`).
4. **Agente Auditor QA Compliance**: verifica estructura del informe, trazabilidad 100% señal↔control/cláusula, cero fugas de PII/secretos y emite el veredicto final:
   - `APROBADO` (riesgo bajo)
   - `APROBADO_CON_CONDICIONES` (riesgo medio — sujeto a firma de cláusulas y controles)
   - `ESCALAR_A_COMITE` (riesgo alto/crítico o hallazgo QA — *Human-in-the-Loop* obligatorio)

## Estructura del Repositorio

```text
AgenteCreaAI/
├── docs/
│   └── ARCHITECTURE.md          # Arquitectura del Crew, scoring, contratos HTTP y extensibilidad
├── web/
│   └── index.html               # Interfaz web interactiva (score visual, 4 agentes y descarga .md)
├── data/
│   ├── tprm_catalog.json        # Catálogo editable de jurisdicciones, señales TPRM y cláusulas
│   ├── ejemplo_proveedor.txt    # Ficha individual de ejemplo
│   └── ejemplo_proveedores.json # Lote JSON de ejemplo (2 proveedores)
├── src/
│   ├── crew_engine.py           # Motor Crew (Agent, Task, CrewContext, Crew, TaskExecution)
│   ├── tprm_agents.py           # Definición y handlers reales de los 4 agentes TPRM
│   ├── input_loader.py          # Lector/validador de archivos (.txt, .md, .json)
│   ├── llm_client.py            # Adaptador opcional OpenAI-compatible / Ollama vía .env
│   ├── workflow.py              # Punto de entrada run_tprm_crew()
│   ├── server.py                # Micro-servicio HTTP (GET /, GET /api/health, POST /api/kickoff)
│   └── cli.py                   # CLI (--demo, --input-file, --output-md, --json)
├── tests/
│   ├── test_crew_engine.py      # Validación del motor Crew y secuencia de handoffs
│   ├── test_tprm_crew.py        # Escenarios Bajo/Medio/Alto/Crítico, PII y cobertura QA
│   └── test_server_and_files.py # Pruebas HTTP reales y carga de archivos
├── .env.example
└── .gitignore
```

## Inicio Rápido

Requiere únicamente **Python 3.9+** (sin paquetes externos obligatorios).

### 1. Interfaz Web + Servicio HTTP

```bash
python3 -m src.server --port 8089
```

Abre `http://127.0.0.1:8089` en tu navegador para:
- Probar los **4 escenarios rápidos** o ingresar antecedentes de cualquier proveedor sin clave.
- Cargar una ficha `.txt`/`.md` o un lote `.json` (`data/ejemplo_proveedores.json`).
- Ver el medidor de riesgo 0–100 por dimensión, el aporte paso a paso de cada uno de los **4 agentes** y copiar/descargar el informe final en `.md`.

### 2. Uso desde CLI o Archivo

```bash
# Ejecutar 3 escenarios demostrativos (Bajo, Medio+PII, Crítico)
python3 -m src.cli --demo

# Evaluar desde archivo y exportar informe en Markdown
python3 -m src.cli --input-file data/ejemplo_proveedor.txt --output-md reports/informe.md

# Evaluar lote JSON
python3 -m src.cli --input-file data/ejemplo_proveedores.json --json
```

### 3. Pruebas Automatizadas

```bash
python3 -m unittest discover -s tests -v
```

> Consulta detalles técnicos, fórmulas de scoring y contrato de `POST /api/kickoff` en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
