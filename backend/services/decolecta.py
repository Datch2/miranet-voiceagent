import logging
import re
from typing import Any

import httpx


DECOLECTA_UNAVAILABLE_MESSAGE = (
    "No pudimos validar tu identidad en este momento, por favor intenta más tarde"
)
logger = logging.getLogger("DecolectaClient")


def _unavailable_error(reason: str) -> dict[str, str]:
    logger.warning("Decolecta identity verification unavailable: %s", reason)
    return {"error": DECOLECTA_UNAVAILABLE_MESSAGE}


class DecolectaError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class DecolectaConfigurationError(DecolectaError):
    def __init__(self):
        super().__init__("Decolecta no está configurado en el servidor.", 503)


class DecolectaInvalidDniError(DecolectaError):
    def __init__(self):
        super().__init__("El DNI debe contener exactamente 8 dígitos.", 400)


class DecolectaNotFoundError(DecolectaError):
    def __init__(self):
        super().__init__("Decolecta no encontró datos para ese DNI.", 404)


class DecolectaAuthenticationError(DecolectaError):
    def __init__(self):
        super().__init__("Decolecta rechazó las credenciales del servidor.", 502)


class DecolectaServiceError(DecolectaError):
    def __init__(self, status_code: int = 502):
        super().__init__(DECOLECTA_UNAVAILABLE_MESSAGE, status_code)


class DecolectaClient:
    def __init__(
        self,
        token: str | None,
        base_url: str = "https://api.decolecta.com",
        timeout: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.token = token.strip() if token else ""
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def lookup_dni(self, dni: str) -> dict[str, str]:
        normalized_dni = dni.strip()
        if not re.fullmatch(r"\d{8}", normalized_dni):
            raise DecolectaInvalidDniError()
        if not self.token:
            raise DecolectaConfigurationError()

        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                response = await client.get(
                    "/v1/reniec/dni",
                    params={"numero": normalized_dni},
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json",
                    },
                )
        except httpx.TimeoutException:
            return _unavailable_error("request timed out")
        except httpx.HTTPError as exc:
            return _unavailable_error(type(exc).__name__)

        if response.status_code in (400, 404, 422):
            return _unavailable_error(f"provider returned HTTP {response.status_code}")
        if response.status_code in (401, 403):
            return _unavailable_error(f"provider returned HTTP {response.status_code}")
        if response.status_code == 429 or response.status_code >= 500:
            return _unavailable_error(f"provider returned HTTP {response.status_code}")
        if not response.is_success:
            return _unavailable_error(f"provider returned HTTP {response.status_code}")

        try:
            payload: Any = response.json()
        except ValueError:
            return _unavailable_error("provider returned invalid JSON")

        if not isinstance(payload, dict):
            return _unavailable_error("provider returned an unexpected response")

        document_number = payload.get("document_number")
        first_name = payload.get("first_name")
        first_last_name = payload.get("first_last_name")
        second_last_name = payload.get("second_last_name")
        if (
            str(document_number or "") != normalized_dni
            or not isinstance(first_name, str)
            or not isinstance(first_last_name, str)
            or not isinstance(second_last_name, str)
        ):
            return _unavailable_error("provider response did not match the requested DNI")

        full_name = payload.get("full_name")
        if not isinstance(full_name, str) or not full_name.strip():
            full_name = " ".join(
                part.strip()
                for part in (first_name, first_last_name, second_last_name)
                if part.strip()
            )

        return {
            "document_number": normalized_dni,
            "first_name": first_name.strip(),
            "first_last_name": first_last_name.strip(),
            "second_last_name": second_last_name.strip(),
            "full_name": full_name.strip(),
        }
