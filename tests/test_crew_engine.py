"""Pruebas unitarias para el motor multi-agente Crew."""

from __future__ import annotations

import unittest

from src.crew_engine import Agent, Crew, CrewContext, CrewValidationError, Task


class TestCrewEngine(unittest.TestCase):
    def test_validation_rejects_empty_agents_or_unknown_agent(self) -> None:
        agent_a = Agent("a", "Agente A", "Rol A", "Objetivo", "Contexto")
        agent_b = Agent("b", "Agente B", "Rol B", "Objetivo", "Contexto")
        task = Task("t1", "T1", "Desc", "Out", agent_b, lambda ctx: ("ok", {"v": 1}), "out1")

        with self.assertRaises(CrewValidationError):
            Crew("empty", [], [task])
        with self.assertRaises(CrewValidationError):
            Crew("unknown", [agent_a], [task])

    def test_kickoff_passes_handoffs_sequentially(self) -> None:
        a1 = Agent("a1", "Uno", "R1", "G1", "B1", ("t1",))
        a2 = Agent("a2", "Dos", "R2", "G2", "B2", ("t2",))

        def step1(ctx: CrewContext):
            return "paso 1 listo", {"base": 10}

        def step2(ctx: CrewContext):
            return "paso 2 listo", {"total": ctx.artifacts["s1"]["base"] + 5}

        crew = Crew(
            "demo",
            [a1, a2],
            [
                Task("t1", "Paso 1", "D1", "E1", a1, step1, "s1"),
                Task("t2", "Paso 2", "D2", "E2", a2, step2, "s2"),
            ],
        )
        ctx, execs = crew.kickoff(CrewContext("C1", "Prov", "desc"))
        self.assertEqual(len(execs), 2)
        self.assertEqual(ctx.artifacts["s2"]["total"], 15)
        self.assertEqual([e.agent_id for e in execs], ["a1", "a2"])


if __name__ == "__main__":
    unittest.main()
