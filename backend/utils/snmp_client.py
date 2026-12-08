import ipaddress

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    get_cmd,
)


class SNMPClientError(Exception):
    """Raised when an SNMP status request cannot be completed."""


async def get_router_status(
    ip_address: str,
    community: str = "public",
    interface_index: int = 1,
) -> dict[str, float | int | str]:
    """Poll standard IF-MIB counters for one explicitly configured interface."""
    try:
        target_ip = str(ipaddress.ip_address(ip_address))
        if interface_index < 1:
            raise ValueError("SNMP interface index must be positive.")
    except ValueError as exc:
        raise SNMPClientError("Invalid router IP address or interface index.") from exc

    interface_oids = {
        "interface_status": f"1.3.6.1.2.1.2.2.1.8.{interface_index}",
        "in_unicast_packets": f"1.3.6.1.2.1.2.2.1.11.{interface_index}",
        "in_nonunicast_packets": f"1.3.6.1.2.1.2.2.1.12.{interface_index}",
        "in_discards": f"1.3.6.1.2.1.2.2.1.13.{interface_index}",
        "in_errors": f"1.3.6.1.2.1.2.2.1.14.{interface_index}",
        "out_unicast_packets": f"1.3.6.1.2.1.2.2.1.17.{interface_index}",
        "out_nonunicast_packets": f"1.3.6.1.2.1.2.2.1.18.{interface_index}",
        "out_discards": f"1.3.6.1.2.1.2.2.1.19.{interface_index}",
        "out_errors": f"1.3.6.1.2.1.2.2.1.20.{interface_index}",
    }
    engine = SnmpEngine()

    try:
        target = await UdpTransportTarget.create(
            (target_ip, 161),
            timeout=1.5,
            retries=0,
        )
        error_indication, error_status, _, var_binds = await get_cmd(
            engine,
            CommunityData(community, mpModel=1),
            target,
            ContextData(),
            *(ObjectType(ObjectIdentity(oid)) for oid in interface_oids.values()),
        )
        if error_indication:
            raise SNMPClientError(f"SNMP request failed: {error_indication}")
        if error_status:
            raise SNMPClientError(f"SNMP agent returned an error: {error_status}")
        if len(var_binds) != len(interface_oids):
            raise SNMPClientError("SNMP agent returned an incomplete interface response.")

        values = {
            key: int(var_bind[1])
            for key, var_bind in zip(interface_oids, var_binds)
        }
    except SNMPClientError:
        raise
    except Exception as exc:
        message = f"Unable to query router over SNMP: {type(exc).__name__}: {exc}"
        raise SNMPClientError(message) from exc
    finally:
        engine.close_dispatcher()

    errors = values["in_errors"] + values["out_errors"]
    discards = values["in_discards"] + values["out_discards"]
    received_packets = (
        values["in_unicast_packets"] + values["in_nonunicast_packets"]
    )
    transmitted_packets = (
        values["out_unicast_packets"] + values["out_nonunicast_packets"]
    )
    dropped_packets = errors + discards
    total_packets = received_packets + transmitted_packets + dropped_packets
    if not total_packets:
        raise SNMPClientError("SNMP counters contain no packet samples.")
    packet_loss = dropped_packets / total_packets * 100

    return {
        "interface_status": "up" if values["interface_status"] == 1 else "down",
        "packet_loss": round(packet_loss, 2),
        "in_errors": values["in_errors"],
        "out_errors": values["out_errors"],
        "in_discards": values["in_discards"],
        "out_discards": values["out_discards"],
        "interface_index": interface_index,
    }
