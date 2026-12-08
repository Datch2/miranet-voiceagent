from backend.config import settings
from backend.services.decolecta import DecolectaClient, DecolectaServiceError


decolecta_client = DecolectaClient(settings.DECOLECTA_API_TOKEN)


async def get_client_by_identifier(
    database,
    login_type: str,
    login_value: str,
) -> dict | None:
    normalized_type = login_type.strip().upper()
    if normalized_type == "DNI":
        person = await decolecta_client.lookup_dni(login_value)
        if "error" in person:
            raise DecolectaServiceError()
        client = await database.get_client_by_identifier("DNI", login_value.strip())
        if not client:
            return None

        verified_client = dict(client)
        verified_client["nombre_decolecta"] = person["full_name"]
        verified_client["dni_verificado"] = True
        return verified_client

    if normalized_type in ("ROUTERSN", "ROUTER_SN"):
        return await database.get_client_by_identifier("RouterSN", login_value.strip())

    raise ValueError("Tipo de identificador no válido.")
