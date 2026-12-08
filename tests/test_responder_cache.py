import json
import unittest
from unittest.mock import AsyncMock, Mock

from backend.agents.responder import ResponderAgent


class ResponderCacheTests(unittest.IsolatedAsyncioTestCase):
    def _mock_ollama_response(self):
        response = Mock()
        response.raise_for_status = Mock()
        response.json.return_value = {
            "message": {
                "content": json.dumps(
                    {
                        "nivel_asignado": "bajo",
                        "diagnostico_causa_raiz": "Consulta general",
                        "porcentaje_confianza": "90%",
                        "respuesta_cliente": "¿En qué puedo ayudarte?",
                    }
                )
            }
        }
        return response

    async def test_identical_contextual_request_is_cached(self):
        responder = ResponderAgent()
        responder.client.post = AsyncMock(return_value=self._mock_ollama_response())

        first_result, first_latency = await responder.generate_response(
            "Quiero consultar mi plan",
            network_status={"nombre": "Router-1", "mem_usage": 40},
        )
        second_result, second_latency = await responder.generate_response(
            "Quiero consultar mi plan",
            network_status={"nombre": "Router-1", "mem_usage": 40},
        )

        self.assertEqual(first_result, second_result)
        self.assertGreaterEqual(first_latency, 0)
        self.assertEqual(second_latency, 0)
        responder.client.post.assert_awaited_once()
        await responder.close()

    async def test_cache_is_bounded_to_twenty_entries(self):
        responder = ResponderAgent()
        responder.client.post = AsyncMock(return_value=self._mock_ollama_response())
        network_status = {"nombre": "Router-1", "mem_usage": 40}

        for index in range(21):
            await responder.generate_response(
                f"Pregunta {index}",
                network_status=network_status,
            )
        await responder.generate_response("Pregunta 0", network_status=network_status)

        self.assertEqual(responder.client.post.await_count, 22)
        self.assertEqual(len(responder.response_cache), 20)
        await responder.close()

    async def test_changed_network_status_does_not_reuse_old_diagnosis(self):
        responder = ResponderAgent()
        responder.client.post = AsyncMock(return_value=self._mock_ollama_response())

        await responder.generate_response(
            "No tengo conexión",
            network_status={
                "nombre": "Router-1",
                "mem_usage": 40,
                "packet_loss": 0.0,
                "interface_status": "up",
            },
        )
        await responder.generate_response(
            "No tengo conexión",
            network_status={
                "nombre": "Router-1",
                "mem_usage": 40,
                "packet_loss": 100.0,
                "interface_status": "down",
            },
        )

        self.assertEqual(responder.client.post.await_count, 2)
        await responder.close()


if __name__ == "__main__":
    unittest.main()
