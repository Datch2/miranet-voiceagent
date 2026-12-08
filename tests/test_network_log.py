import tempfile
import unittest
from pathlib import Path

from backend.utils.network_log import read_router_network_log


class RouterNetworkLogTests(unittest.TestCase):
    def test_reads_latest_packet_loss_and_interface_state_for_router(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "network.log"
            log_path.write_text(
                "router=RT000002 interface_status=up packet_loss=0 scenario=normal\n"
                "router=RT000001 interface_status=down packet_loss=100 scenario=other\n"
                "router=RT000002 interface_status=down packet_loss=100 scenario=timeout\n",
                encoding="utf-8",
            )

            logs, metrics = read_router_network_log("RT000002", log_path)

        self.assertIn("scenario=timeout", logs)
        self.assertNotIn("RT000001", logs)
        self.assertEqual(metrics["packet_loss"], 100.0)
        self.assertEqual(metrics["interface_status"], "down")

    def test_reports_missing_log_without_fabricating_metrics(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "missing.log"
            logs, metrics = read_router_network_log("RT000002", log_path)

        self.assertIn("does not exist", logs)
        self.assertEqual(metrics, {})


if __name__ == "__main__":
    unittest.main()
