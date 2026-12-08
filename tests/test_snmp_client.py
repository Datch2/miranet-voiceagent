import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from backend.utils.snmp_client import SNMPClientError, get_router_status


class SNMPClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_interface_status_and_estimates_packet_loss(self):
        response_values = [1, 100, 0, 1, 2, 100, 0, 0, 1]
        var_binds = [(f"oid-{index}", value) for index, value in enumerate(response_values)]
        engine = SimpleNamespace(close_dispatcher=Mock())

        with (
            patch("backend.utils.snmp_client.SnmpEngine", return_value=engine),
            patch(
                "backend.utils.snmp_client.UdpTransportTarget.create",
                new=AsyncMock(return_value=object()),
            ),
            patch(
                "backend.utils.snmp_client.CommunityData",
                return_value="readonly-community",
            ) as community_data,
            patch(
                "backend.utils.snmp_client.get_cmd",
                new=AsyncMock(return_value=(None, 0, 0, var_binds)),
            ) as get_cmd,
        ):
            result = await get_router_status("192.0.2.10", "readonly", 3)

        self.assertEqual(result["interface_status"], "up")
        self.assertEqual(result["in_errors"], 2)
        self.assertEqual(result["out_errors"], 1)
        self.assertEqual(result["in_discards"], 1)
        self.assertEqual(result["packet_loss"], 1.96)
        self.assertEqual(result["interface_index"], 3)
        community_data.assert_called_once_with("readonly", mpModel=1)
        self.assertEqual(get_cmd.await_args.args[1], "readonly-community")
        engine.close_dispatcher.assert_called_once()

    async def test_snmp_timeout_raises_for_the_log_fallback(self):
        engine = SimpleNamespace(close_dispatcher=Mock())
        with (
            patch("backend.utils.snmp_client.SnmpEngine", return_value=engine),
            patch(
                "backend.utils.snmp_client.UdpTransportTarget.create",
                new=AsyncMock(return_value=object()),
            ),
            patch(
                "backend.utils.snmp_client.get_cmd",
                new=AsyncMock(side_effect=TimeoutError("timeout")),
            ),
        ):
            with self.assertRaises(SNMPClientError):
                await get_router_status("192.0.2.10")

    async def test_rejects_invalid_ip_without_sending_snmp(self):
        with patch("backend.utils.snmp_client.get_cmd", new=AsyncMock()) as get_cmd:
            with self.assertRaises(SNMPClientError):
                await get_router_status("not-an-ip")

        get_cmd.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
