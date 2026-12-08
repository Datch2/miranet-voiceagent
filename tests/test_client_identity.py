import unittest
from unittest.mock import AsyncMock, patch

from backend.services.decolecta import (
    DecolectaNotFoundError,
    DecolectaServiceError,
)
from backend.utils.client_identity import get_client_by_identifier


class FakeDatabase:
    def __init__(self, client):
        self.client = client
        self.identifier = None

    async def get_client_by_identifier(self, login_type, login_value):
        self.identifier = (login_type, login_value)
        return self.client


class ClientIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_dni_requires_decolecta_and_local_router_record(self):
        database = FakeDatabase(
            {
                "id": 1,
                "dni": "12345678",
                "router_sn": "RT000001",
            }
        )
        person = {
            "document_number": "12345678",
            "full_name": "ANA PEREZ LOPEZ",
        }

        with patch(
            "backend.utils.client_identity.decolecta_client.lookup_dni",
            new_callable=AsyncMock,
            return_value=person,
        ) as lookup_dni:
            client = await get_client_by_identifier(database, "DNI", "12345678")

        lookup_dni.assert_awaited_once_with("12345678")
        self.assertEqual(database.identifier, ("DNI", "12345678"))
        self.assertEqual(client["nombre_decolecta"], "ANA PEREZ LOPEZ")
        self.assertTrue(client["dni_verificado"])

    async def test_router_lookup_does_not_call_decolecta(self):
        database = FakeDatabase({"router_sn": "RT000001"})

        with patch(
            "backend.utils.client_identity.decolecta_client.lookup_dni",
            new_callable=AsyncMock,
        ) as lookup_dni:
            client = await get_client_by_identifier(database, "RouterSN", "RT000001")

        lookup_dni.assert_not_awaited()
        self.assertEqual(database.identifier, ("RouterSN", "RT000001"))
        self.assertEqual(client["router_sn"], "RT000001")

    async def test_dni_not_found_by_provider_never_uses_local_record(self):
        database = FakeDatabase({"dni": "12345678"})

        with patch(
            "backend.utils.client_identity.decolecta_client.lookup_dni",
            new_callable=AsyncMock,
            side_effect=DecolectaNotFoundError(),
        ):
            with self.assertRaises(DecolectaNotFoundError):
                await get_client_by_identifier(database, "DNI", "12345678")

        self.assertIsNone(database.identifier)

    async def test_friendly_provider_error_does_not_use_local_record(self):
        database = FakeDatabase({"dni": "12345678"})

        with patch(
            "backend.utils.client_identity.decolecta_client.lookup_dni",
            new_callable=AsyncMock,
            return_value={"error": "No pudimos validar tu identidad"},
        ):
            with self.assertRaises(DecolectaServiceError):
                await get_client_by_identifier(database, "DNI", "12345678")

        self.assertIsNone(database.identifier)


if __name__ == "__main__":
    unittest.main()
