"""Motor Multi-Agente por Roles (patrón CrewAI) en Python puro.

Componentes:
- Agent: define rol, objetivo, contexto (backstory) y herramientas autorizadas.
- Task: unidad de trabajo asignada a un agente con salida esperada.
- CrewContext: estado compartido y registro de handoffs entre agentes.
- Crew: valida el equipo, ejecuta las tareas en secuencia y retorna traza completa.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable


class CrewValidationError(ValueError):
    """Error lanzado cuando la definición del equipo o tareas es inválida."""


@dataclass(frozen=True)
class Agent:
    """Agente especializado dentro del equipo (Crew)."""

    id: str
    name: str
    role: str
    goal: str
    backstory: str
    tools: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "goal": self.goal,
            "backstory": self.backstory,
            "tools": list(self.tools),
        }


@dataclass
class CrewContext:
    """Memoria compartida del Crew para handoffs explícitos entre tareas."""

    case_id: str
    vendor_name: str
    raw_input: str
    mode: str = "local"
    artifacts: dict[str, Any] = field(default_factory=dict)


TaskHandler = Callable[[CrewContext], tuple[str, dict[str, Any]]]


@dataclass(frozen=True)
class Task:
    """Tarea delegada a un agente específico del Crew."""

    id: str
    title: str
    description: str
    expected_output: str
    agent: Agent
    handler: TaskHandler
    output_key: str


@dataclass(frozen=True)
class TaskExecution:
    """Registro auditable del trabajo ejecutado por un agente."""

    step: int
    task_id: str
    task_title: str
    agent_id: str
    agent_name: str
    agent_role: str
    tools_used: list[str]
    duration_ms: float
    summary: str
    output_key: str
    output: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CrewResult:
    """Resultado consolidado de una ejecución completa del Crew."""

    case_id: str
    vendor_name: str
    mode: str
    verdict: str
    risk_score: int
    risk_level: str
    final_report_markdown: str
    qa_passed: bool
    pii_redacted: list[str]
    tasks: list[TaskExecution]
    artifacts: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "vendor_name": self.vendor_name,
            "mode": self.mode,
            "verdict": self.verdict,
            "risk_score": self.risk_score,
            "risk_level": self.risk_level,
            "qa_passed": self.qa_passed,
            "pii_redacted": list(self.pii_redacted),
            "final_report_markdown": self.final_report_markdown,
            "tasks": [task.to_dict() for task in self.tasks],
            "artifacts": self.artifacts,
        }


class Crew:
    """Orquestador secuencial de agentes especializados con trazabilidad de handoffs."""

    def __init__(self, name: str, agents: list[Agent], tasks: list[Task]) -> None:
        self.name = name
        self.agents = list(agents)
        self.tasks = list(tasks)
        self._validate()

    def _validate(self) -> None:
        if not self.agents:
            raise CrewValidationError("El Crew requiere al menos un agente.")
        if not self.tasks:
            raise CrewValidationError("El Crew requiere al menos una tarea.")

        agent_ids = {agent.id for agent in self.agents}
        seen_task_ids: set[str] = set()
        seen_output_keys: set[str] = set()

        for task in self.tasks:
            if task.agent.id not in agent_ids:
                raise CrewValidationError(
                    f"La tarea '{task.id}' referencia al agente '{task.agent.id}', que no pertenece al Crew."
                )
            if task.id in seen_task_ids:
                raise CrewValidationError(f"ID de tarea duplicado: '{task.id}'.")
            if task.output_key in seen_output_keys:
                raise CrewValidationError(f"output_key duplicado en el Crew: '{task.output_key}'.")
            seen_task_ids.add(task.id)
            seen_output_keys.add(task.output_key)

    def kickoff(self, context: CrewContext) -> tuple[CrewContext, list[TaskExecution]]:
        """Ejecuta todas las tareas en orden pasando artefactos mediante CrewContext."""
        executions: list[TaskExecution] = []

        for step, task in enumerate(self.tasks, start=1):
            started = time.perf_counter()
            summary, output = task.handler(context)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 3)

            context.artifacts[task.output_key] = output
            executions.append(
                TaskExecution(
                    step=step,
                    task_id=task.id,
                    task_title=task.title,
                    agent_id=task.agent.id,
                    agent_name=task.agent.name,
                    agent_role=task.agent.role,
                    tools_used=list(task.agent.tools),
                    duration_ms=elapsed_ms,
                    summary=summary,
                    output_key=task.output_key,
                    output=output,
                )
            )

        return context, executions
