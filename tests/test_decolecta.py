import unittest

import httpx

from backend.services.decolecta import (
    DecolectaClient,
    DecolectaConfigurationError,
    DecolectaInvalidDniError,
    DECOLECTA_UNAVAILABLE_MESSAGE,
)


class DecolectaClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_lookup_sends_bearer_token_and_parses_person(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(
                200,
                json={
                    "first_name": "ANA MARIA",
                    "first_last_name": "PEREZ",
                    "second_last_name": "LOPEZ",
                    "full_name": "PEREZ LOPEZ ANA MARIA",
                    "document_number": "12345678",
                },
            )

        client = DecolectaClient(
            "test-token",
            transport=httpx.MockTransport(handler),
        )
        person = await client.lookup_dni("12345678")

        self.assertEqual(person["full_name"], "PEREZ LOPEZ ANA MARIA")
        self.assertEqual(requests[0].url.params["numero"], "12345678")
        self.assertEqual(
            requests[0].headers["Authorization"],
            "Bearer test-token",
        )
        self.assertEqual(requests[0].url.path, "/v1/reniec/dni")

    async def test_rejects_invalid_dni_before_request(self):
        client = DecolectaClient("test-token")

        with self.assertRaises(DecolectaInvalidDniError):
            await client.lookup_dni("1234")

    async def test_requires_token(self):
        client = DecolectaClient(None)

        with self.assertRaises(DecolectaConfigurationError):
            await client.lookup_dni("12345678")

    async def test_maps_provider_not_found_and_authentication_errors(self):
        def not_found_handler(request):
            self.assertEqual(request.method, "GET")
            return httpx.Response(404, json={"message": "not found"})

        client = DecolectaClient(
            "test-token",
            transport=httpx.MockTransport(not_found_handler),
        )
        self.assertEqual(
            await client.lookup_dni("12345678"),
            {"error": DECOLECTA_UNAVAILABLE_MESSAGE},
        )

        def unauthorized_handler(request):
            self.assertEqual(request.method, "GET")
            return httpx.Response(401, json={"message": "unauthorized"})

        client = DecolectaClient(
            "test-token",
            transport=httpx.MockTransport(unauthorized_handler),
        )
        self.assertEqual(
            await client.lookup_dni("12345678"),
            {"error": DECOLECTA_UNAVAILABLE_MESSAGE},
        )

    async def test_returns_friendly_error_for_mismatched_response(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            return httpx.Response(
                200,
                json={
                    "first_name": "ANA",
                    "first_last_name": "PEREZ",
                    "second_last_name": "LOPEZ",
                    "document_number": "87654321",
                },
            )

        client = DecolectaClient(
            "test-token",
            transport=httpx.MockTransport(handler),
        )
        self.assertEqual(
            await client.lookup_dni("12345678"),
            {"error": DECOLECTA_UNAVAILABLE_MESSAGE},
        )

    async def test_returns_friendly_error_for_provider_failure_and_timeout(self):
        for response in (
            httpx.Response(500),
            httpx.TimeoutException("provider timeout"),
        ):
            def handler(request, response=response):
                if isinstance(response, Exception):
                    raise response
                return response

            client = DecolectaClient(
                "test-token",
                transport=httpx.MockTransport(handler),
            )
            self.assertEqual(
                await client.lookup_dni("12345678"),
                {"error": DECOLECTA_UNAVAILABLE_MESSAGE},
            )


if __name__ == "__main__":
    unittest.main()
