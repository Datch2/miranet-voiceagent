import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend.agents.orchestrator import OrchestratorAgent
from backend.utils.snmp_client import SNMPClientError


class OrchestratorNetworkStatusTests(unittest.IsolatedAsyncioTestCase):
    async def _process_segment(
        self,
        audio: bool,
        transcription: str = "No tengo conexión",
    ):
        agent = OrchestratorAgent.__new__(OrchestratorAgent)
        agent.active_sessions = {
            "test-session": {
                "audio_buffer": bytearray(b"\0" * 3200) if audio else bytearray(),
                "sequence_counter": 0,
                "history": [],
                "network_monitor": SimpleNamespace(
                    packet_intervals=[],
                    get_summary=lambda: {
                        "avg_jitter_ms": 0,
                        "packet_loss_rate": 0,
                        "avg_bandwidth_kbps": 0,
                    },
                ),
                "client_info": {
                    "id": 2,
                    "nombre": "Test Client",
                    "router_sn": "RT000002",
                    "zona_id": 2,
                    "zona_nombre": "Sur",
                },
                "network_status": {
                    "packet_loss": 0.0,
                    "interface_status": "up",
                },
            }
        }
        agent.transcriber = SimpleNamespace(
            transcribe=AsyncMock(return_value=(transcription, 1))
        )
        agent.responder = SimpleNamespace(
            generate_response=AsyncMock(
                return_value=(
                    {
                        "nivel_asignado": "alto",
                        "diagnostico_causa_raiz": "Pérdida de señal",
                        "porcentaje_confianza": "95%",
                        "respuesta_cliente": "Estamos revisando la conexión.",
                    },
                    1,
                )
            )
        )
        agent._handle_remediation_and_update_status = AsyncMock()

        with (
            patch(
                "backend.agents.orchestrator.settings.ROUTER_SNMP_IPS",
                {},
            ),
            patch(
                "backend.agents.orchestrator.db.get_latest_router_latency",
                new=AsyncMock(return_value=12),
            ),
            patch(
                "backend.agents.orchestrator.db.log_voice_interaction",
                new=AsyncMock(),
            ),
            patch(
                "backend.agents.orchestrator.db.create_incident_and_report",
                new=AsyncMock(),
            ),
            patch(
                "backend.agents.orchestrator.db.log_network_metrics",
                new=AsyncMock(),
            ),
            patch(
                "backend.agents.orchestrator.read_router_network_log",
                return_value=(
                    "router=RT000002 interface_status=down packet_loss=100",
                    {"packet_loss": 100.0, "interface_status": "down"},
                ),
            ),
        ):
            if audio:
                result = await agent.process_audio_segment("test-session")
            else:
                result = await agent.process_text_segment(
                    "test-session", transcription
                )

        return result, agent.responder.generate_response

    async def test_text_rule_classification_returns_enriched_status_without_llm(self):
        result, responder = await self._process_segment(audio=False)

        self.assertEqual(result["intent"], "alto")
        self.assertEqual(result["network_status"]["packet_loss"], 100.0)
        self.assertEqual(result["network_status"]["interface_status"], "down")
        responder.assert_not_awaited()

    async def test_audio_rule_classification_returns_enriched_status_without_llm(self):
        result, responder = await self._process_segment(audio=True)

        self.assertEqual(result["intent"], "alto")
        self.assertEqual(result["network_status"]["packet_loss"], 100.0)
        self.assertEqual(result["network_status"]["interface_status"], "down")
        responder.assert_not_awaited()

    async def test_unmatched_text_is_sent_to_the_llm(self):
        result, responder = await self._process_segment(
            audio=False,
            transcription="Quiero consultar el estado de mi plan",
        )

        self.assertEqual(result["intent"], "alto")
        responder.assert_awaited_once()

    def test_rules_normalize_accents_and_match_severity_phrases(self):
        for phrase in ("No tengo internet", "sin conexión", "servicio caído", "no navega"):
            result = OrchestratorAgent._classify_with_rules(phrase)
            self.assertEqual(result["nivel_asignado"], "alto")

        for phrase in ("Está lento", "El servicio va y viene"):
            result = OrchestratorAgent._classify_with_rules(phrase)
            self.assertEqual(result["nivel_asignado"], "medio")

        self.assertIsNone(
            OrchestratorAgent._classify_with_rules("Quiero consultar mi plan")
        )

    async def test_configured_router_uses_snmp_instead_of_log(self):
        agent = OrchestratorAgent.__new__(OrchestratorAgent)
        session = {
            "client_info": {"router_sn": "RT000002"},
            "network_status": {"nombre": "Router-2", "mem_usage": 40},
            "network_monitor": SimpleNamespace(packet_intervals=[]),
        }
        snmp_metrics = {
            "packet_loss": 1.25,
            "interface_status": "up",
            "in_errors": 1,
            "out_errors": 0,
            "interface_index": 1,
        }
        with (
            patch(
                "backend.agents.orchestrator.settings.ROUTER_SNMP_IPS",
                {"RT000002": "192.0.2.10"},
            ),
            patch(
                "backend.agents.orchestrator.db.get_latest_router_latency",
                new=AsyncMock(return_value=12),
            ),
            patch(
                "backend.agents.orchestrator.get_router_status",
                new=AsyncMock(return_value=snmp_metrics),
            ) as get_status,
            patch(
                "backend.agents.orchestrator.read_router_network_log",
            ) as read_log,
        ):
            result = await agent._get_enriched_network_status(session)

        get_status.assert_awaited_once()
        read_log.assert_not_called()
        self.assertEqual(result["network_source"], "snmp")
        self.assertEqual(result["packet_loss"], 1.25)

    async def test_snmp_failure_falls_back_to_router_log(self):
        agent = OrchestratorAgent.__new__(OrchestratorAgent)
        session = {
            "client_info": {"router_sn": "RT000002"},
            "network_status": {"nombre": "Router-2", "mem_usage": 40},
            "network_monitor": SimpleNamespace(packet_intervals=[]),
        }
        with (
            patch(
                "backend.agents.orchestrator.settings.ROUTER_SNMP_IPS",
                {"RT000002": "192.0.2.10"},
            ),
            patch(
                "backend.agents.orchestrator.db.get_latest_router_latency",
                new=AsyncMock(return_value=12),
            ),
            patch(
                "backend.agents.orchestrator.get_router_status",
                new=AsyncMock(side_effect=SNMPClientError("timeout")),
            ),
            patch(
                "backend.agents.orchestrator.read_router_network_log",
                return_value=(
                    "router=RT000002 interface_status=down packet_loss=100",
                    {"packet_loss": 100.0, "interface_status": "down"},
                ),
            ) as read_log,
        ):
            result = await agent._get_enriched_network_status(session)

        read_log.assert_called_once_with("RT000002")
        self.assertEqual(result["network_source"], "log")
        self.assertEqual(result["packet_loss"], 100.0)


if __name__ == "__main__":
    unittest.main()
