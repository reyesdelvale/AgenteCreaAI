"""Pruebas de integración del Crew TPRM (4 agentes colaborando)."""

from __future__ import annotations

import unittest

from src.llm_client import LLMConfig, LLMConfigurationError, OpenAICompatibleClient
from src.workflow import run_tprm_crew


class TestTPRMCrew(unittest.TestCase):
    def test_low_risk_vendor_is_approved(self) -> None:
        result = run_tprm_crew(
            "NubeSegura Chile SpA",
            "Proveedor SaaS en Chile con certificación ISO 27001 y contrato marco formal. No accede a datos personales.",
            case_id="TPRM-LOW",
        )
        self.assertEqual(result.verdict, "APROBADO")
        self.assertEqual(result.risk_level, "bajo")
        self.assertEqual(result.risk_score, 0)
        self.assertEqual(result.artifacts["investigation"]["signals_detected"], [])
        self.assertTrue(result.qa_passed)
        self.assertEqual(len(result.tasks), 4)
        self.assertEqual(
            [t.agent_id for t in result.tasks],
            ["investigator", "risk_analyst", "report_writer", "qa_auditor"],
        )

    def test_medium_risk_with_pii_redacts_and_approves_with_conditions(self) -> None:
        result = run_tprm_crew(
            "Impulso Digital Agencia",
            "Agencia de marketing en Chile que solicita base de clientes con correos (ana@cliente.cl) y RUT 12.345.678-9, sin certificación ISO 27001 y con subcontratistas.",
            case_id="TPRM-MED",
        )
        self.assertEqual(result.verdict, "APROBADO_CON_CONDICIONES")
        self.assertEqual(result.risk_level, "medio")
        self.assertEqual(result.artifacts["investigation"]["mitigants"], [])
        self.assertTrue(result.qa_passed)
        self.assertIn("email", result.pii_redacted)
        self.assertIn("rut_dni", result.pii_redacted)
        self.assertNotIn("ana@cliente.cl", result.final_report_markdown)
        self.assertNotIn("12.345.678-9", result.final_report_markdown)
        clause_ids = [c["id"] for c in result.artifacts["risk_analysis"]["recommended_clauses"]]
        self.assertIn("CL-DPA", clause_ids)
        self.assertIn("CL-SUB", clause_ids)

    def test_high_risk_offshore_cash_vendor_escalates_to_committee(self) -> None:
        result = run_tprm_crew(
            "Global Offshore Trading Ltd.",
            "Proveedor en Islas Caimán para logística urgente sin contrato formal que pide pagos en efectivo a cuenta personal y no entrega socios ni beneficiario final.",
            case_id="TPRM-HIGH",
        )
        self.assertEqual(result.verdict, "ESCALAR_A_COMITE")
        self.assertIn(result.risk_level, {"alto", "critico"})
        self.assertGreaterEqual(result.risk_score, 50)
        self.assertEqual(result.artifacts["investigation"]["service_scope"], "Logística / Suministro operacional")
        self.assertEqual(result.artifacts["investigation"]["mitigants"], [])
        self.assertTrue(result.qa_passed)

    def test_sanctions_signal_forces_critical_escalation(self) -> None:
        result = run_tprm_crew(
            "Consultora Riesgo",
            "Proveedor con coincidencia en lista restrictiva OFAC.",
            case_id="TPRM-CRIT",
        )
        self.assertEqual(result.risk_level, "critico")
        self.assertEqual(result.verdict, "ESCALAR_A_COMITE")

    def test_empty_description_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            run_tprm_crew("Prov", "   ")

    def test_llm_config_validation(self) -> None:
        with self.assertRaises(LLMConfigurationError):
            OpenAICompatibleClient(LLMConfig(base_url="ftp://bad", model="llama3.2"))
        with self.assertRaises(LLMConfigurationError):
            OpenAICompatibleClient(LLMConfig(base_url="http://localhost:11434/v1", model=""))


if __name__ == "__main__":
    unittest.main()
